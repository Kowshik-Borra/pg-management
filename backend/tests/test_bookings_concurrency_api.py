from concurrent.futures import ThreadPoolExecutor
from datetime import date
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import create_access_token
from app.database.connection import get_db
from app.database.rls import clear_rls_context
from app.main import create_app
from app.models import Bed, PGProperty, Tenant
from tests.conftest import seed_owner_hierarchy


def _activate_property(db_super_session: Session, prop_id: uuid.UUID) -> None:
    prop = db_super_session.get(PGProperty, prop_id)
    assert prop is not None
    prop.status = "ACTIVE"
    db_super_session.commit()


def test_booking_to_checkout_full_lifecycle_and_back_to_back_dates(
    client: TestClient,
    db_super_session: Session,
) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="bk_a", slug="bk-a")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="bk_b", slug="bk-b")
    _activate_property(db_super_session, owner_a["property_id"])

    tenant2 = Tenant(
        owner_id=owner_a["owner_id"],
        full_name="Second Tenant",
        phone="+919876549999",
        status="PROSPECT",
    )
    db_super_session.add(tenant2)
    db_super_session.commit()

    tok_a, _ = create_access_token(
        user_id=owner_a["owner_user_id"],
        role="PG_OWNER",
        owner_id=owner_a["owner_id"],
    )
    tok_b, _ = create_access_token(
        user_id=owner_b["owner_user_id"],
        role="PG_OWNER",
        owner_id=owner_b["owner_id"],
    )
    headers_a = {"Authorization": f"Bearer {tok_a}"}
    headers_b = {"Authorization": f"Bearer {tok_b}"}

    # 1. Create booking (PENDING)
    bk_res = client.post(
        "/api/v1/bookings",
        headers=headers_a,
        json={
            "property_id": str(owner_a["property_id"]),
            "tenant_id": str(owner_a["tenant_id"]),
            "preferred_bed_id": str(owner_a["bed_id"]),
            "requested_start_date": "2026-01-01",
            "requested_end_date": "2026-02-01",
            "agreed_monthly_rent": "10000.00",
            "agreed_deposit": "15000.00",
        },
    )
    assert bk_res.status_code == 201
    booking_id = bk_res.json()["data"]["id"]
    assert bk_res.json()["data"]["status"] == "PENDING"

    # Cannot check-in before approval (no allocation yet) -> 404; Owner B gets 404 on approve/cancel.
    assert client.patch(f"/api/v1/bookings/{booking_id}/approve", headers=headers_b).status_code == 404
    assert client.patch(f"/api/v1/bookings/{booking_id}/cancel", headers=headers_b).status_code == 404

    # 2. Approve booking -> CONFIRMED, bed RESERVED, allocation RESERVED (NOT ACTIVE!)
    app_res = client.patch(f"/api/v1/bookings/{booking_id}/approve", headers=headers_a)
    assert app_res.status_code == 200
    assert app_res.json()["data"]["booking"]["status"] == "CONFIRMED"
    alloc = app_res.json()["data"]["allocation"]
    alloc_id = alloc["id"]
    assert alloc["status"] == "RESERVED"
    assert alloc["checked_in_at"] is None

    beds_after_app = client.get(f"/api/v1/rooms/{owner_a['room_id']}/beds", headers=headers_a).json()["data"]
    assert beds_after_app[0]["status"] == "RESERVED"

    # Re-approving CONFIRMED booking fails (409).
    assert client.patch(f"/api/v1/bookings/{booking_id}/approve", headers=headers_a).status_code == 409

    # Cannot check out before check-in (409).
    assert client.post(f"/api/v1/allocations/{alloc_id}/check-out", headers=headers_a).status_code == 409

    # Overlapping booking for [2026-01-15, 2026-02-15) is rejected (409).
    overlap_bk = client.post(
        "/api/v1/bookings",
        headers=headers_a,
        json={
            "property_id": str(owner_a["property_id"]),
            "tenant_id": str(tenant2.id),
            "preferred_bed_id": str(owner_a["bed_id"]),
            "requested_start_date": "2026-01-15",
            "requested_end_date": "2026-02-15",
            "agreed_monthly_rent": "10000.00",
        },
    )
    assert overlap_bk.status_code == 409

    # Back-to-back booking [2026-02-01, 2026-03-01) is allowed!
    b2b_bk = client.post(
        "/api/v1/bookings",
        headers=headers_a,
        json={
            "property_id": str(owner_a["property_id"]),
            "tenant_id": str(tenant2.id),
            "preferred_bed_id": str(owner_a["bed_id"]),
            "requested_start_date": "2026-02-01",
            "requested_end_date": "2026-03-01",
            "agreed_monthly_rent": "10000.00",
        },
    )
    assert b2b_bk.status_code == 201
    b2b_id = b2b_bk.json()["data"]["id"]
    b2b_app = client.patch(f"/api/v1/bookings/{b2b_id}/approve", headers=headers_a)
    assert b2b_app.status_code == 200

    # Cancelling b2b before check-in cancels allocation and keeps history.
    assert client.patch(f"/api/v1/bookings/{b2b_id}/cancel", headers=headers_a).status_code == 200

    # 3. Check-in -> allocation ACTIVE, bed OCCUPIED.
    ci_res = client.post(f"/api/v1/allocations/{alloc_id}/check-in", headers=headers_a)
    assert ci_res.status_code == 200
    assert ci_res.json()["data"]["status"] == "ACTIVE"
    beds_after_ci = client.get(f"/api/v1/rooms/{owner_a['room_id']}/beds", headers=headers_a).json()["data"]
    assert beds_after_ci[0]["status"] == "OCCUPIED"

    # Cancelling after check-in is rejected (409).
    assert client.patch(f"/api/v1/bookings/{booking_id}/cancel", headers=headers_a).status_code == 409

    # 4. Check-out -> allocation CLOSED, bed AVAILABLE, stay history preserved.
    co_res = client.post(
        f"/api/v1/allocations/{alloc_id}/check-out",
        headers=headers_a,
        json={"end_date": "2026-01-25", "bed_status": "AVAILABLE"},
    )
    assert co_res.status_code == 200
    assert co_res.json()["data"]["status"] == "CLOSED"
    assert co_res.json()["data"]["end_date"] == "2026-01-25"
    beds_after_co = client.get(f"/api/v1/rooms/{owner_a['room_id']}/beds", headers=headers_a).json()["data"]
    assert beds_after_co[0]["status"] == "AVAILABLE"

    stays = client.get(f"/api/v1/tenants/{owner_a['tenant_id']}/stays", headers=headers_a)
    assert stays.status_code == 200
    assert len(stays.json()["data"]) == 1
    assert stays.json()["data"][0]["status"] == "CLOSED"


def test_concurrent_booking_approvals_allow_only_one(
    db_super_session: Session,
    app_engine,
) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="conc_a", slug="conc-a")
    _activate_property(db_super_session, owner_a["property_id"])

    tenant2 = Tenant(
        owner_id=owner_a["owner_id"],
        full_name="Concurrent Tenant 2",
        phone="+919876548888",
        status="PROSPECT",
    )
    db_super_session.add(tenant2)
    db_super_session.commit()

    tok_a, _ = create_access_token(
        user_id=owner_a["owner_user_id"],
        role="PG_OWNER",
        owner_id=owner_a["owner_id"],
    )
    headers_a = {"Authorization": f"Bearer {tok_a}"}

    app = create_app()
    SessionFactory = sessionmaker(bind=app_engine, autoflush=False, expire_on_commit=False)

    def _override_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            try:
                clear_rls_context(db)
                db.rollback()
            except Exception:
                pass
            db.close()

    app.dependency_overrides[get_db] = _override_db

    with TestClient(app) as tc:
        b1 = tc.post(
            "/api/v1/bookings",
            headers=headers_a,
            json={
                "property_id": str(owner_a["property_id"]),
                "tenant_id": str(owner_a["tenant_id"]),
                "preferred_bed_id": str(owner_a["bed_id"]),
                "requested_start_date": "2026-04-01",
                "requested_end_date": "2026-05-01",
                "agreed_monthly_rent": "10000.00",
            },
        ).json()["data"]["id"]

        b2 = tc.post(
            "/api/v1/bookings",
            headers=headers_a,
            json={
                "property_id": str(owner_a["property_id"]),
                "tenant_id": str(tenant2.id),
                "preferred_bed_id": str(owner_a["bed_id"]),
                "requested_start_date": "2026-04-01",
                "requested_end_date": "2026-05-01",
                "agreed_monthly_rent": "10000.00",
            },
        ).json()["data"]["id"]

    def _approve(booking_id: str) -> int:
        with TestClient(app) as tc_worker:
            res = tc_worker.patch(f"/api/v1/bookings/{booking_id}/approve", headers=headers_a)
            return res.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_approve, [b1, b2]))

    assert sorted(results) == [200, 409]
