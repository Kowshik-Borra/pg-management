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


def test_authenticated_enquiry_tracking_lifecycle_withdrawal_and_guest_claiming(
    client: TestClient,
    db_super_session: Session,
) -> None:
    rate_limiter.reset()
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="u_inq_a", slug="u-inq-pg")
    prop_a = db_super_session.get(PGProperty, owner_a["property_id"])
    assert prop_a is not None
    prop_a.status = "ACTIVE"
    db_super_session.commit()

    headers_owner = _owner_headers(owner_a)
    assert client.put(
        f"/api/v1/properties/{prop_a.id}/listing",
        headers=headers_owner,
        json={"locality": "Indiranagar", "food_availability": "INCLUDED"},
    ).status_code == 200
    assert client.patch(
        f"/api/v1/properties/{prop_a.id}/listing/publish",
        headers=headers_owner,
        json={"is_published": True},
    ).status_code == 200

    # Two independent self-registered tenant users (no tenant_id profile yet).
    t1_reg = client.post(
        "/api/v1/auth/register-tenant",
        json={"email": "t1.enq@example.com", "password": "TenantPassword123!", "full_name": "Tenant One"},
    )
    t2_reg = client.post(
        "/api/v1/auth/register-tenant",
        json={"email": "same.guest@example.com", "password": "TenantPassword123!", "full_name": "Tenant Two"},
    )
    assert t1_reg.status_code == 201 and t2_reg.status_code == 201
    t1_headers = {"Authorization": f"Bearer {t1_reg.json()['data']['access_token']}"}
    t2_headers = {"Authorization": f"Bearer {t2_reg.json()['data']['access_token']}"}
    t2_user_id = t2_reg.json()["data"]["user"]["id"]

    future_date = (date.today() + timedelta(days=7)).isoformat()

    # 1. Authenticated Tenant 1 submits enquiry (with spoofed user_id ignored) -> auto-linked!
    sub_res = client.post(
        "/api/v1/public/properties/u-inq-pg/enquiries",
        headers=t1_headers,
        json={
            "visitor_name": "Tenant One",
            "visitor_phone": "9888800001",
            "visitor_email": "t1.enq@example.com",
            "preferred_move_in_date": future_date,
            "preferred_room_type": "DOUBLE",
            "message": "Need quiet room",
            "user_id": t2_user_id,
        },
    )
    assert sub_res.status_code == 201
    sub_data = sub_res.json()["data"]
    assert sub_data["linked_to_account"] is True
    assert sub_data["claim_token"] is None
    inq1_id = sub_data["id"]

    # Onboarding state automatically moves to ENQUIRY_PENDING.
    dash_t1 = client.get("/api/v1/dashboard/tenant", headers=t1_headers)
    assert dash_t1.status_code == 200
    assert dash_t1.json()["data"]["onboarding_state"] == "ENQUIRY_PENDING"

    # Tenant 1 lists & inspects own enquiry (without private owner fields); Tenant 2 sees empty list and 404.
    my_list = client.get("/api/v1/inquiries/me", headers=t1_headers)
    assert my_list.status_code == 200
    assert my_list.json()["meta"]["total_items"] == 1
    item = my_list.json()["data"][0]
    assert item["id"] == inq1_id
    assert item["property_name"] == prop_a.name
    assert item["property_locality"] == "Indiranagar"
    assert "owner_id" not in item
    assert "source_ip" not in item

    assert client.get(f"/api/v1/inquiries/me/{inq1_id}", headers=t1_headers).status_code == 200
    assert client.get("/api/v1/inquiries/me", headers=t2_headers).json()["data"] == []
    assert client.get(f"/api/v1/inquiries/me/{inq1_id}", headers=t2_headers).status_code == 404

    # 2. Owner status lifecycle: NEW -> CONTACTED -> APPROVED valid; backward APPROVED -> CONTACTED rejected.
    assert client.patch(
        f"/api/v1/inquiries/{inq1_id}",
        headers=headers_owner,
        json={"status": "CONTACTED", "owner_notes": "Call scheduled"},
    ).status_code == 200
    assert client.patch(
        f"/api/v1/inquiries/{inq1_id}",
        headers=headers_owner,
        json={"status": "APPROVED", "owner_notes": "Bed available for visit"},
    ).status_code == 200
    bad_back = client.patch(
        f"/api/v1/inquiries/{inq1_id}",
        headers=headers_owner,
        json={"status": "CONTACTED"},
    )
    assert bad_back.status_code == 409
    assert bad_back.json()["error_code"] == "INVALID_INQUIRY_TRANSITION"

    # 3. Tenant 1 withdraws own enquiry; owner can no longer approve/convert withdrawn enquiry.
    w_res = client.post(f"/api/v1/inquiries/me/{inq1_id}/withdraw", headers=t1_headers)
    assert w_res.status_code == 200
    assert w_res.json()["data"]["status"] == "WITHDRAWN"
    assert client.patch(
        f"/api/v1/inquiries/{inq1_id}",
        headers=headers_owner,
        json={"status": "APPROVED"},
    ).status_code == 409

    # 4. Guest submits anonymously with Tenant 2's email -> Tenant 2 does NOT auto-own it; requires valid single-use claim token!
    guest_res = client.post(
        "/api/v1/public/properties/u-inq-pg/enquiries",
        json={
            "visitor_name": "Guest Applicant",
            "visitor_phone": "9777700002",
            "visitor_email": "same.guest@example.com",
            "preferred_move_in_date": future_date,
        },
    )
    assert guest_res.status_code == 201
    guest_data = guest_res.json()["data"]
    assert guest_data["linked_to_account"] is False
    claim_code = guest_data["claim_token"]
    assert claim_code

    # Security check: matching email alone does NOT expose guest enquiry to Tenant 2!
    assert client.get("/api/v1/inquiries/me", headers=t2_headers).json()["data"] == []

    # Bad token rejected; valid claim code attaches to Tenant 1; replay fails single-use guard.
    assert client.post(
        "/api/v1/inquiries/claim",
        headers=t1_headers,
        json={"claim_token": "invalid-claim-token-value-12345"},
    ).status_code == 404

    claimed = client.post(
        "/api/v1/inquiries/claim",
        headers=t1_headers,
        json={"claim_token": claim_code},
    )
    assert claimed.status_code == 200
    assert claimed.json()["data"]["id"] == guest_data["id"]
    assert claimed.json()["data"]["claimed_at"] is not None

    replay = client.post(
        "/api/v1/inquiries/claim",
        headers=t2_headers,
        json={"claim_token": claim_code},
    )
    assert replay.status_code == 404
