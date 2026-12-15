from datetime import date, datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import BedAllocation, Booking, PGProperty
from tests.conftest import seed_owner_hierarchy


def _activate_stay_for_owner(
    db: Session,
    owner_data: dict,
    *,
    start_offset_days: int = 0,
) -> BedAllocation:
    today = date.today()
    booking = Booking(
        owner_id=owner_data["owner_id"],
        property_id=owner_data["property_id"],
        tenant_id=owner_data["tenant_id"],
        preferred_room_id=owner_data["room_id"],
        preferred_bed_id=owner_data["bed_id"],
        requested_start_date=today + timedelta(days=start_offset_days),
        agreed_monthly_rent=10000,
        agreed_deposit=15000,
        status="CONFIRMED",
    )
    db.add(booking)
    db.flush()

    alloc = BedAllocation(
        owner_id=owner_data["owner_id"],
        property_id=owner_data["property_id"],
        tenant_id=owner_data["tenant_id"],
        bed_id=owner_data["bed_id"],
        booking_id=booking.id,
        start_date=today + timedelta(days=start_offset_days),
        monthly_rent=10000,
        status="ACTIVE",
        checked_in_at=datetime.now(timezone.utc),
        checked_in_by=owner_data["owner_user_id"],
    )
    db.add(alloc)
    db.commit()
    return alloc


def test_complaints_lifecycle_ownership_and_isolation(
    client: TestClient,
    db_super_session: Session,
) -> None:
    data_a = seed_owner_hierarchy(db_super_session, email_prefix="cmp_a", slug="cmp-a")
    data_b = seed_owner_hierarchy(db_super_session, email_prefix="cmp_b", slug="cmp-b")

    prop_a = db_super_session.get(PGProperty, data_a["property_id"])
    assert prop_a is not None
    prop_a.status = "ACTIVE"
    db_super_session.commit()

    tok_owner_a, _ = create_access_token(
        user_id=data_a["owner_user_id"], role="PG_OWNER", owner_id=data_a["owner_id"]
    )
    tok_owner_b, _ = create_access_token(
        user_id=data_b["owner_user_id"], role="PG_OWNER", owner_id=data_b["owner_id"]
    )
    tok_tenant_a, _ = create_access_token(
        user_id=data_a["tenant_user_id"], role="TENANT", tenant_id=data_a["tenant_id"]
    )
    tok_tenant_b, _ = create_access_token(
        user_id=data_b["tenant_user_id"], role="TENANT", tenant_id=data_b["tenant_id"]
    )

    # Tenant without an active/reserved stay cannot file a complaint
    no_stay_res = client.post(
        "/api/v1/complaints",
        headers={"Authorization": f"Bearer {tok_tenant_a}"},
        json={
            "category": "WIFI",
            "priority": "HIGH",
            "title": "Router offline",
            "description": "Wi-Fi on floor 1 has been down since morning.",
        },
    )
    assert no_stay_res.status_code == 403
    assert no_stay_res.json()["error_code"] == "ACTIVE_STAY_REQUIRED"

    # Activate stay for Tenant A
    _activate_stay_for_owner(db_super_session, data_a)

    # Tenant stay options returns Owner A's property
    opt_res = client.get(
        "/api/v1/complaints/stay-options",
        headers={"Authorization": f"Bearer {tok_tenant_a}"},
    )
    assert opt_res.status_code == 200
    assert len(opt_res.json()["data"]) == 1
    assert opt_res.json()["data"][0]["property_id"] == str(data_a["property_id"])

    # Tenant cannot file complaint against Owner B's property (404)
    wrong_prop_res = client.post(
        "/api/v1/complaints",
        headers={"Authorization": f"Bearer {tok_tenant_a}"},
        json={
            "property_id": str(data_b["property_id"]),
            "category": "PLUMBING",
            "priority": "MEDIUM",
            "title": "Tap leaking",
            "description": "Bathroom tap leaks continuously.",
        },
    )
    assert wrong_prop_res.status_code == 404

    # Tenant A submits complaint
    create_res = client.post(
        "/api/v1/complaints",
        headers={"Authorization": f"Bearer {tok_tenant_a}"},
        json={
            "category": "WIFI",
            "priority": "HIGH",
            "title": "Router offline",
            "description": "Wi-Fi on floor 1 has been down since morning.",
        },
    )
    assert create_res.status_code == 201
    complaint = create_res.json()["data"]
    assert complaint["status"] == "OPEN"
    assert len(complaint["updates"]) == 1
    cid = complaint["id"]

    # Tenant A sees own complaint; Tenant B and Owner B get 404
    assert (
        client.get(f"/api/v1/complaints/me/{cid}", headers={"Authorization": f"Bearer {tok_tenant_a}"}).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/complaints/me/{cid}", headers={"Authorization": f"Bearer {tok_tenant_b}"}).status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/complaints/{cid}", headers={"Authorization": f"Bearer {tok_owner_b}"}).status_code == 404
    )
    assert (
        client.patch(
            f"/api/v1/complaints/{cid}",
            headers={"Authorization": f"Bearer {tok_owner_b}"},
            json={"status": "IN_PROGRESS"},
        ).status_code
        == 404
    )

    # Owner A cannot jump OPEN -> CLOSED directly
    bad_jump = client.patch(
        f"/api/v1/complaints/{cid}",
        headers={"Authorization": f"Bearer {tok_owner_a}"},
        json={"status": "CLOSED", "comment": "Skipping directly"},
    )
    assert bad_jump.status_code == 409
    assert bad_jump.json()["error_code"] == "INVALID_COMPLAINT_TRANSITION"

    # Owner A transitions: OPEN -> IN_PROGRESS -> RESOLVED -> CLOSED
    step1 = client.patch(
        f"/api/v1/complaints/{cid}",
        headers={"Authorization": f"Bearer {tok_owner_a}"},
        json={"status": "IN_PROGRESS", "comment": "ISP technician scheduled for 4 PM."},
    )
    assert step1.status_code == 200
    assert step1.json()["data"]["status"] == "IN_PROGRESS"

    step2 = client.patch(
        f"/api/v1/complaints/{cid}",
        headers={"Authorization": f"Bearer {tok_owner_a}"},
        json={"status": "RESOLVED", "comment": "Router replaced and signal verified."},
    )
    assert step2.status_code == 200
    assert step2.json()["data"]["status"] == "RESOLVED"
    assert step2.json()["data"]["resolved_at"] is not None

    step3 = client.patch(
        f"/api/v1/complaints/{cid}",
        headers={"Authorization": f"Bearer {tok_owner_a}"},
        json={"status": "CLOSED", "comment": "Confirmed with resident."},
    )
    assert step3.status_code == 200
    assert step3.json()["data"]["status"] == "CLOSED"
    assert len(step3.json()["data"]["updates"]) == 4

    # Cannot transition out of CLOSED
    closed_retry = client.patch(
        f"/api/v1/complaints/{cid}",
        headers={"Authorization": f"Bearer {tok_owner_a}"},
        json={"status": "IN_PROGRESS"},
    )
    assert closed_retry.status_code == 409
