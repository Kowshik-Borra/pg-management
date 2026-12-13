from datetime import date, timedelta
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.rate_limit import rate_limiter
from app.core.security import create_access_token
from app.models import PGProperty
from tests.conftest import seed_owner_hierarchy


def _owner_headers(owner_dict: dict[str, uuid.UUID]) -> dict[str, str]:
    tok, _ = create_access_token(
        user_id=owner_dict["owner_user_id"],
        role="PG_OWNER",
        owner_id=owner_dict["owner_id"],
    )
    return {"Authorization": f"Bearer {tok}"}


def test_public_booking_enquiry_anti_spam_owner_isolation_and_booking_conversion(
    client: TestClient,
    db_super_session: Session,
) -> None:
    rate_limiter.reset()
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="inq_a", slug="inq-pg-a")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="inq_b", slug="inq-pg-b")

    prop_a = db_super_session.get(PGProperty, owner_a["property_id"])
    assert prop_a is not None
    prop_a.status = "ACTIVE"
    db_super_session.commit()

    headers_a = _owner_headers(owner_a)
    headers_b = _owner_headers(owner_b)
    tenant_tok, _ = create_access_token(
        user_id=owner_a["tenant_user_id"],
        role="TENANT",
        tenant_id=owner_a["tenant_id"],
    )
    tenant_headers = {"Authorization": f"Bearer {tenant_tok}"}

    future_start = date.today() + timedelta(days=10)
    future_end = future_start + timedelta(days=30)

    # 1. Unpublished listing rejects enquiries (404).
    assert (
        client.post(
            "/api/v1/public/properties/inq-pg-a/enquiries",
            json={
                "visitor_name": "Kiran Rao",
                "visitor_phone": "9888877777",
                "preferred_move_in_date": future_start.isoformat(),
            },
        ).status_code
        == 404
    )

    # Publish property A.
    assert client.patch(
        f"/api/v1/properties/{prop_a.id}/listing/publish",
        headers=headers_a,
        json={"is_published": True},
    ).status_code == 200

    # 2. Honeypot trap rejects spam bot submissions (422).
    spam_res = client.post(
        "/api/v1/public/properties/inq-pg-a/enquiries",
        json={
            "visitor_name": "Spam Bot",
            "visitor_phone": "9888877776",
            "preferred_move_in_date": future_start.isoformat(),
            "website": "http://spam.example.com",
        },
    )
    assert spam_res.status_code == 422
    assert spam_res.json()["error_code"] == "SPAM_DETECTED"

    # 3. Past move-in date rejected (422).
    past_res = client.post(
        "/api/v1/public/properties/inq-pg-a/enquiries",
        json={
            "visitor_name": "Past Visitor",
            "visitor_phone": "9888877775",
            "preferred_move_in_date": (date.today() - timedelta(days=2)).isoformat(),
        },
    )
    assert past_res.status_code == 422
    assert past_res.json()["error_code"] == "INVALID_MOVE_IN_DATE"

    # 4. Valid enquiry submission creates NEW inquiry without allocating any beds.
    ok_res = client.post(
        "/api/v1/public/properties/inq-pg-a/enquiries",
        json={
            "visitor_name": "Kiran Rao",
            "visitor_phone": "9888877777",
            "visitor_email": "kiran.rao@pgconnect.com",
            "preferred_move_in_date": future_start.isoformat(),
            "preferred_room_type": "DOUBLE",
            "message": "Interested in sharing room",
        },
    )
    assert ok_res.status_code == 201
    inq_data = ok_res.json()["data"]
    assert inq_data["status"] == "NEW"
    assert "owner_id" not in inq_data
    inq_id = inq_data["id"]

    # Available beds on public property remain untouched (enquiry does NOT allocate a bed).
    pub_detail = client.get(
        f"/api/v1/public/properties/inq-pg-a?move_in_date={future_start.isoformat()}"
    ).json()["data"]
    assert pub_detail["available_beds"] == 1

    # 5. Cross-owner gets 404; Tenant gets 403.
    assert client.get(f"/api/v1/inquiries/{inq_id}", headers=headers_b).status_code == 404
    assert client.patch(
        f"/api/v1/inquiries/{inq_id}",
        headers=headers_b,
        json={"status": "CONTACTED"},
    ).status_code == 404
    assert client.get("/api/v1/inquiries", headers=tenant_headers).status_code == 403

    # 6. Owner A reviews -> approves inquiry (still does NOT reserve a bed!).
    assert client.patch(
        f"/api/v1/inquiries/{inq_id}",
        headers=headers_a,
        json={"status": "CONTACTED", "owner_notes": "Spoke via phone"},
    ).status_code == 200
    assert client.patch(
        f"/api/v1/inquiries/{inq_id}",
        headers=headers_a,
        json={"status": "APPROVED"},
    ).status_code == 200

    pub_still_free = client.get(
        f"/api/v1/public/properties/inq-pg-a?move_in_date={future_start.isoformat()}"
    ).json()["data"]
    assert pub_still_free["available_beds"] == 1

    # 7. Owner A converts inquiry -> creates tenant + PENDING booking; then approves -> bed reserved -> public avail drops to 0.
    conv_res = client.post(
        f"/api/v1/inquiries/{inq_id}/convert-booking",
        headers=headers_a,
        json={
            "preferred_bed_id": str(owner_a["bed_id"]),
            "requested_start_date": future_start.isoformat(),
            "requested_end_date": future_end.isoformat(),
            "agreed_monthly_rent": "9500.00",
            "agreed_deposit": "12000.00",
        },
    )
    assert conv_res.status_code == 200
    conv_data = conv_res.json()["data"]
    assert conv_data["inquiry"]["status"] == "CONVERTED"
    booking_id = conv_data["booking"]["id"]

    # Terminal CONVERTED inquiry cannot be rejected afterwards.
    assert (
        client.patch(
            f"/api/v1/inquiries/{inq_id}",
            headers=headers_a,
            json={"status": "REJECTED"},
        ).status_code
        == 409
    )

    # Approving the created booking reserves the bed and updates public availability cleanly to 0!
    assert (
        client.patch(
            f"/api/v1/bookings/{booking_id}/approve",
            headers=headers_a,
            json={"bed_id": str(owner_a["bed_id"])},
        ).status_code
        == 200
    )
    pub_after_reserve = client.get(
        f"/api/v1/public/properties/inq-pg-a?move_in_date={future_start.isoformat()}&end_date={future_end.isoformat()}"
    ).json()["data"]
    assert pub_after_reserve["available_beds"] == 0

    # 8. Second enquiry on the same bed dates: conversion revalidates and blocks overlap (409 BED_OVERLAP_CONFLICT).
    second_inq = client.post(
        "/api/v1/public/properties/inq-pg-a/enquiries",
        json={
            "visitor_name": "Neha Singh",
            "visitor_phone": "9777766666",
            "preferred_move_in_date": future_start.isoformat(),
        },
    )
    assert second_inq.status_code == 201
    second_id = second_inq.json()["data"]["id"]

    overlap_conv = client.post(
        f"/api/v1/inquiries/{second_id}/convert-booking",
        headers=headers_a,
        json={
            "preferred_bed_id": str(owner_a["bed_id"]),
            "requested_start_date": future_start.isoformat(),
            "requested_end_date": future_end.isoformat(),
            "agreed_monthly_rent": "9500.00",
        },
    )
    assert overlap_conv.status_code == 409
    assert overlap_conv.json()["error_code"] == "BED_OVERLAP_CONFLICT"


def test_public_enquiry_rate_limit_blocks_spam_bursts(
    client: TestClient,
    db_super_session: Session,
) -> None:
    rate_limiter.reset()
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="rl_inq", slug="rl-inq-pg")
    prop_a = db_super_session.get(PGProperty, owner_a["property_id"])
    assert prop_a is not None
    prop_a.status = "ACTIVE"
    db_super_session.commit()

    headers_a = _owner_headers(owner_a)
    assert client.patch(
        f"/api/v1/properties/{prop_a.id}/listing/publish",
        headers=headers_a,
        json={"is_published": True},
    ).status_code == 200

    move_in = (date.today() + timedelta(days=5)).isoformat()
    # Default limit is 5 per minute per IP. 6th submission must return 429.
    for idx in range(5):
        res = client.post(
            "/api/v1/public/properties/rl-inq-pg/enquiries",
            json={
                "visitor_name": f"Visitor {idx}",
                "visitor_phone": f"999990000{idx}",
                "preferred_move_in_date": move_in,
            },
        )
        assert res.status_code == 201

    blocked = client.post(
        "/api/v1/public/properties/rl-inq-pg/enquiries",
        json={
            "visitor_name": "Visitor 5",
            "visitor_phone": "9999900005",
            "preferred_move_in_date": move_in,
        },
    )
    assert blocked.status_code == 429
    assert blocked.json()["error_code"] == "RATE_LIMIT_EXCEEDED"
