from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path
import uuid

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.database.connection import get_db
from app.database.rls import clear_rls_context, set_rls_context
from app.main import create_app
from app.models import (
    Bed,
    Building,
    Floor,
    OwnerProfile,
    PGProperty,
    Room,
    Tenant,
    User,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]

TRUNCATE_ALL_SQL = """
TRUNCATE TABLE
    audit_logs,
    notifications,
    announcements,
    complaint_updates,
    complaints,
    booking_inquiries,
    food_menu_items,
    food_menus,
    property_amenities,
    property_listings,
    expenses,
    deposit_transactions,
    deposits,
    payment_refunds,
    payment_allocations,
    rent_adjustments,
    rent_payments,
    rent_invoices,
    bed_allocations,
    bookings,
    tenants,
    beds,
    rooms,
    floors,
    buildings,
    property_images,
    pg_properties,
    password_reset_tokens,
    refresh_tokens,
    owner_profiles,
    users
RESTART IDENTITY CASCADE;
"""


def _require_test_urls() -> tuple[str, str]:
    settings = get_settings()
    if not settings.test_database_url or not settings.test_migration_database_url:
        raise pytest.UsageError(
            "TEST_DATABASE_URL and TEST_MIGRATION_DATABASE_URL must be set in backend/.env "
            "pointing to the dedicated PostgreSQL test database (pg_connect_test)."
        )
    if "sqlite" in settings.test_database_url.lower() or "sqlite" in settings.test_migration_database_url.lower():
        raise pytest.UsageError("SQLite is not allowed; configure PostgreSQL test URLs.")
    return settings.test_database_url, settings.test_migration_database_url


@pytest.fixture(scope="session")
def migration_engine() -> Generator[Engine, None, None]:
    _, migration_url = _require_test_urls()
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", migration_url.replace("%", "%%"))

    command.upgrade(alembic_cfg, "head")
    engine = create_engine(migration_url, pool_pre_ping=True)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def app_engine(migration_engine: Engine) -> Generator[Engine, None, None]:
    app_url, _ = _require_test_urls()
    engine = create_engine(app_url, pool_pre_ping=True)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(autouse=True)
def clean_database(migration_engine: Engine) -> Generator[None, None, None]:
    with migration_engine.begin() as conn:
        conn.execute(text(TRUNCATE_ALL_SQL))
    yield


@pytest.fixture()
def db_super_session(migration_engine: Engine) -> Generator[Session, None, None]:
    """Session connected as schema owner (bypasses RLS) for fixture setup."""
    SessionMaker = sessionmaker(bind=migration_engine, autoflush=False, expire_on_commit=False)
    session = SessionMaker()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def app_session_factory(app_engine: Engine) -> sessionmaker[Session]:
    """Session factory connected as non-superuser `pgconnect_app` (enforces RLS)."""
    return sessionmaker(bind=app_engine, autoflush=False, expire_on_commit=False)


@pytest.fixture()
def db_session(app_engine: Engine) -> Generator[Session, None, None]:
    """
    Transactional per-test session using SAVEPOINT + outer rollback.
    Any session.commit() inside endpoints commits only the savepoint,
    and the outer transaction rolls back cleanly when the test ends.
    """
    connection = app_engine.connect()
    outer_tx = connection.begin()
    session = Session(
        bind=connection,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        yield session
    finally:
        session.close()
        if outer_tx.is_active:
            outer_tx.rollback()
        connection.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to the rollback-isolated PostgreSQL test session."""
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        try:
            yield db_session
        finally:
            try:
                clear_rls_context(db_session)
            except Exception:
                db_session.rollback()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def seed_owner_hierarchy(
    session: Session,
    *,
    email_prefix: str = "owner1",
    slug: str = "skyline-pg",
    approval_status: str = "APPROVED",
) -> dict[str, uuid.UUID]:
    """Create a user, owner_profile, property, building, floor, room, bed, and tenant."""
    admin = User(
        email=f"{email_prefix}-admin@example.com",
        password_hash="hashed_pw",
        full_name="Super Admin",
        role="SUPER_ADMIN",
        status="ACTIVE",
    )
    owner_user = User(
        email=f"{email_prefix}@example.com",
        password_hash="hashed_pw",
        full_name=f"{email_prefix} User",
        role="PG_OWNER",
        status="ACTIVE" if approval_status == "APPROVED" else "PENDING",
        is_active=approval_status == "APPROVED",
    )
    tenant_user = User(
        email=f"{email_prefix}-tenant@example.com",
        password_hash="hashed_pw",
        full_name=f"{email_prefix} Tenant User",
        role="TENANT",
        status="ACTIVE",
    )
    session.add_all([admin, owner_user, tenant_user])
    session.flush()

    owner_profile = OwnerProfile(
        user_id=owner_user.id,
        business_name=f"{email_prefix} Homes",
        approval_status=approval_status,
        approved_by=admin.id if approval_status == "APPROVED" else None,
        approved_at=datetime.now(timezone.utc) if approval_status == "APPROVED" else None,
    )
    session.add(owner_profile)
    session.flush()

    prop = PGProperty(
        owner_id=owner_profile.id,
        name=f"{email_prefix} PG",
        slug=slug,
        property_type="CO_LIVING",
        address_line1="100 Main Road",
        city="Bengaluru",
        state="Karnataka",
        pincode="560001",
    )
    session.add(prop)
    session.flush()

    building = Building(owner_id=owner_profile.id, property_id=prop.id, name="Block A")
    session.add(building)
    session.flush()

    floor = Floor(
        owner_id=owner_profile.id,
        property_id=prop.id,
        building_id=building.id,
        floor_number=1,
        name="Floor 1",
    )
    session.add(floor)
    session.flush()

    room = Room(
        owner_id=owner_profile.id,
        property_id=prop.id,
        floor_id=floor.id,
        room_number="101",
        room_type="DOUBLE",
        capacity=2,
        monthly_rent=10000,
        security_deposit=15000,
    )
    session.add(room)
    session.flush()

    bed = Bed(
        owner_id=owner_profile.id,
        property_id=prop.id,
        room_id=room.id,
        bed_number="101-A",
        monthly_rent=10000,
    )
    tenant = Tenant(
        owner_id=owner_profile.id,
        user_id=tenant_user.id,
        full_name=f"{email_prefix} Resident",
        phone=f"+9198{uuid.uuid4().int % 10**8:08d}",
        status="ACTIVE",
    )
    session.add_all([bed, tenant])
    session.commit()

    return {
        "admin_id": admin.id,
        "owner_user_id": owner_user.id,
        "owner_id": owner_profile.id,
        "property_id": prop.id,
        "building_id": building.id,
        "floor_id": floor.id,
        "room_id": room.id,
        "bed_id": bed.id,
        "tenant_user_id": tenant_user.id,
        "tenant_id": tenant.id,
    }


__all__ = ["seed_owner_hierarchy", "set_rls_context"]
