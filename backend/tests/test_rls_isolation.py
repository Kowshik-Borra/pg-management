from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session, sessionmaker

from app.models import Announcement, AuditLog, BedAllocation, Expense, PGProperty, RentInvoice, Tenant
from tests.conftest import seed_owner_hierarchy, set_rls_context


def test_rls_isolates_owners_and_prevents_cross_owner_mutations(
    db_super_session: Session,
    app_session_factory: sessionmaker[Session],
) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="rls_a", slug="rls-a")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="rls_b", slug="rls-b")

    # Add an expense for Owner B
    db_super_session.add(
        Expense(
            owner_id=owner_b["owner_id"],
            property_id=owner_b["property_id"],
            category="ELECTRICITY",
            amount=Decimal("4500.00"),
            expense_date=date(2026, 1, 10),
        )
    )
    db_super_session.commit()

    # Verify non-superuser app role cannot bypass RLS.
    with app_session_factory() as session:
        with session.begin():
            rolbypass = session.execute(
                text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
            ).one()
            assert rolbypass.rolsuper is False
            assert rolbypass.rolbypassrls is False

        # Without RLS context set, queries return 0 rows (fail-closed).
        with session.begin():
            assert session.scalars(select(PGProperty)).all() == []

        # With Owner A context, only Owner A's property and tenants are visible.
        session.begin()
        try:
            set_rls_context(
                session,
                user_id=owner_a["owner_user_id"],
                role="PG_OWNER",
                owner_id=owner_a["owner_id"],
            )
            visible_props = session.scalars(select(PGProperty)).all()
            assert [p.id for p in visible_props] == [owner_a["property_id"]]
            assert session.scalars(select(Expense)).all() == []

            # Cross-owner INSERT as Owner A using Owner B's owner_id must fail RLS WITH CHECK.
            spoofed = Expense(
                owner_id=owner_b["owner_id"],
                property_id=owner_b["property_id"],
                category="WATER",
                amount=Decimal("500.00"),
                expense_date=date(2026, 1, 11),
            )
            session.add(spoofed)
            with pytest.raises(ProgrammingError):
                session.flush()
        finally:
            session.rollback()

        # In a new pooled transaction with no context set, previous Owner A context must NOT leak!
        with session.begin():
            assert session.scalars(select(PGProperty)).all() == []


def test_rls_tenant_restrictions_and_super_admin_access(
    db_super_session: Session,
    app_session_factory: sessionmaker[Session],
) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="ten_a", slug="ten-a")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="ten_b", slug="ten-b")

    alloc_a = BedAllocation(
        owner_id=owner_a["owner_id"],
        property_id=owner_a["property_id"],
        tenant_id=owner_a["tenant_id"],
        bed_id=owner_a["bed_id"],
        start_date=date(2026, 1, 1),
        monthly_rent=Decimal("10000.00"),
        status="ACTIVE",
        checked_in_at=datetime.now(timezone.utc),
        checked_in_by=owner_a["owner_user_id"],
    )
    db_super_session.add(alloc_a)
    db_super_session.flush()

    inv_a = RentInvoice(
        owner_id=owner_a["owner_id"],
        property_id=owner_a["property_id"],
        tenant_id=owner_a["tenant_id"],
        allocation_id=alloc_a.id,
        invoice_number="TEN-INV-1",
        billing_period_start=date(2026, 1, 1),
        billing_period_end=date(2026, 2, 1),
        due_date=date(2026, 1, 5),
        amount_due=Decimal("10000.00"),
    )
    ann_a = Announcement(
        owner_id=owner_a["owner_id"],
        property_id=owner_a["property_id"],
        title="Water Maintenance",
        body="Tank cleaning on Sunday",
    )
    ann_b = Announcement(
        owner_id=owner_b["owner_id"],
        property_id=owner_b["property_id"],
        title="Other Owner Notice",
        body="Should not be visible to Owner A tenant",
    )
    exp_a = Expense(
        owner_id=owner_a["owner_id"],
        property_id=owner_a["property_id"],
        category="INTERNET",
        amount=Decimal("2000.00"),
        expense_date=date(2026, 1, 2),
    )
    db_super_session.add_all([inv_a, ann_a, ann_b, exp_a])
    db_super_session.commit()

    with app_session_factory() as session:
        # Tenant A sees own tenant record, own invoice, and Owner A property announcement only.
        with session.begin():
            set_rls_context(
                session,
                user_id=owner_a["tenant_user_id"],
                role="TENANT",
                tenant_id=owner_a["tenant_id"],
            )
            assert [t.id for t in session.scalars(select(Tenant)).all()] == [owner_a["tenant_id"]]
            assert [i.id for i in session.scalars(select(RentInvoice)).all()] == [inv_a.id]
            assert [a.id for a in session.scalars(select(Announcement)).all()] == [ann_a.id]
            # Tenants cannot see owner expenses.
            assert session.scalars(select(Expense)).all() == []

        # SUPER_ADMIN sees across all owners.
        with session.begin():
            set_rls_context(
                session,
                user_id=owner_a["admin_id"],
                role="SUPER_ADMIN",
            )
            all_props = session.scalars(select(PGProperty)).all()
            assert {p.id for p in all_props} == {owner_a["property_id"], owner_b["property_id"]}


def test_audit_logs_append_only_for_app_role(
    db_super_session: Session,
    app_session_factory: sessionmaker[Session],
) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="aud", slug="aud-pg")

    with app_session_factory() as session:
        session.begin()
        try:
            set_rls_context(
                session,
                user_id=owner_a["owner_user_id"],
                role="PG_OWNER",
                owner_id=owner_a["owner_id"],
            )
            log = AuditLog(
                owner_id=owner_a["owner_id"],
                actor_user_id=owner_a["owner_user_id"],
                actor_role="PG_OWNER",
                action="CREATE_PROPERTY",
                entity_type="pg_properties",
                entity_id=owner_a["property_id"],
            )
            session.add(log)
            session.flush()

            # App role cannot UPDATE or DELETE audit_logs.
            with pytest.raises(ProgrammingError):
                session.execute(
                    text("UPDATE audit_logs SET action = 'TAMPERED' WHERE id = :id"),
                    {"id": log.id},
                )
        finally:
            session.rollback()
