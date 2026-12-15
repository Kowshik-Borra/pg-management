from datetime import date, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import PGProperty, PropertyListing
from app.services.notifications_service import NotificationService
from tests.conftest import seed_owner_hierarchy


def test_persistent_notifications_events_dedupe_and_isolation(
    client: TestClient,
    db_session: Session,
    db_super_session: Session,
) -> None:
    data_a = seed_owner_hierarchy(db_super_session, email_prefix="ntf_a", slug="ntf-a")
    data_b = seed_owner_hierarchy(db_super_session, email_prefix="ntf_b", slug="ntf-b")

    prop_a = db_super_session.get(PGProperty, data_a["property_id"])
    assert prop_a is not None
    prop_a.status = "ACTIVE"
    listing_a = PropertyListing(
        owner_id=data_a["owner_id"],
        property_id=data_a["property_id"],
        is_published=True,
    )
    db_super_session.add(listing_a)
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

    # 1. Authenticated tenant submits enquiry -> notifies Owner A, and Owner reviews -> notifies Tenant A
    enq_res = client.post(
        "/api/v1/public/properties/ntf-a/enquiries",
        headers={"Authorization": f"Bearer {tok_tenant_a}"},
        json={
            "visitor_name": "Enquiring Tenant",
            "visitor_phone": "+919876543210",
            "visitor_email": "enq.tenant@example.com",
            "preferred_move_in_date": str(date.today() + timedelta(days=5)),
            "preferred_room_type": "DOUBLE",
            "message": "Is breakfast included?",
        },
    )
    assert enq_res.status_code == 201
    inquiry_id = enq_res.json()["data"]["id"]

    # Owner A receives NEW_BOOKING_ENQUIRY notification; Owner B sees 0
    owner_a_list = client.get(
        "/api/v1/notifications",
        headers={"Authorization": f"Bearer {tok_owner_a}"},
    )
    assert owner_a_list.status_code == 200
    owner_a_items = owner_a_list.json()["data"]
    assert any(item["notification_type"] == "NEW_BOOKING_ENQUIRY" for item in owner_a_items)
    notif_id = owner_a_items[0]["id"]

    owner_b_list = client.get(
        "/api/v1/notifications",
        headers={"Authorization": f"Bearer {tok_owner_b}"},
    )
    assert owner_b_list.status_code == 200
    assert len(owner_b_list.json()["data"]) == 0

    # Owner B cannot mark Owner A's notification as read
    assert (
        client.patch(
            f"/api/v1/notifications/{notif_id}/read",
            headers={"Authorization": f"Bearer {tok_owner_b}"},
        ).status_code
        == 404
    )

    # Owner A updates enquiry -> Tenant A receives ENQUIRY_STATUS_UPDATED
    upd_res = client.patch(
        f"/api/v1/inquiries/{inquiry_id}",
        headers={"Authorization": f"Bearer {tok_owner_a}"},
        json={"status": "CONTACTED", "owner_notes": "Call scheduled tomorrow at 11 AM."},
    )
    assert upd_res.status_code == 200

    # Owner A books + approves Tenant A -> Tenant A receives RESERVATION_CONFIRMED
    bk_res = client.post(
        "/api/v1/bookings",
        headers={"Authorization": f"Bearer {tok_owner_a}"},
        json={
            "property_id": str(data_a["property_id"]),
            "tenant_id": str(data_a["tenant_id"]),
            "preferred_room_id": str(data_a["room_id"]),
            "preferred_bed_id": str(data_a["bed_id"]),
            "requested_start_date": str(date.today() + timedelta(days=5)),
            "agreed_monthly_rent": "10000.00",
            "agreed_deposit": "15000.00",
        },
    )
    assert bk_res.status_code == 201
    booking_id = bk_res.json()["data"]["id"]
    app_res = client.patch(
        f"/api/v1/bookings/{booking_id}/approve",
        headers={"Authorization": f"Bearer {tok_owner_a}"},
        json={"bed_id": str(data_a["bed_id"])},
    )
    assert app_res.status_code == 200

    # Tenant A sees both ENQUIRY_STATUS_UPDATED and RESERVATION_CONFIRMED
    tenant_notifs = client.get(
        "/api/v1/notifications",
        headers={"Authorization": f"Bearer {tok_tenant_a}"},
    )
    assert tenant_notifs.status_code == 200
    types = {item["notification_type"] for item in tenant_notifs.json()["data"]}
    assert {"ENQUIRY_STATUS_UPDATED", "RESERVATION_CONFIRMED"}.issubset(types)

    # Unread count matches and read/read-all updates cleanly
    cnt_before = client.get(
        "/api/v1/notifications/unread-count",
        headers={"Authorization": f"Bearer {tok_tenant_a}"},
    ).json()["data"]["unread_count"]
    assert cnt_before >= 2

    first_tid = tenant_notifs.json()["data"][0]["id"]
    mark_one = client.patch(
        f"/api/v1/notifications/{first_tid}/read",
        headers={"Authorization": f"Bearer {tok_tenant_a}"},
    )
    assert mark_one.status_code == 200
    assert mark_one.json()["data"]["is_read"] is True

    mark_all = client.post(
        "/api/v1/notifications/read-all",
        headers={"Authorization": f"Bearer {tok_tenant_a}"},
    )
    assert mark_all.status_code == 200
    assert (
        client.get(
            "/api/v1/notifications/unread-count",
            headers={"Authorization": f"Bearer {tok_tenant_a}"},
        ).json()["data"]["unread_count"]
        == 0
    )

    # Deduplication check: identical event_key dispatched twice creates only 1 notification
    ns = NotificationService(db_session)
    with db_session.begin_nested():
        n1 = ns.notify_user(
            user_id=data_b["owner_user_id"],
            owner_id=data_b["owner_id"],
            notification_type="TEST_EVENT",
            title="Idempotent Event",
            message="Once only",
            event_key="dedupe:test:key:1",
        )
        n2 = ns.notify_user(
            user_id=data_b["owner_user_id"],
            owner_id=data_b["owner_id"],
            notification_type="TEST_EVENT",
            title="Idempotent Event",
            message="Once only",
            event_key="dedupe:test:key:1",
        )
    db_session.commit()
    assert n1 == n2
    owner_b_after = client.get(
        "/api/v1/notifications",
        headers={"Authorization": f"Bearer {tok_owner_b}"},
    ).json()["data"]
    assert len([x for x in owner_b_after if x["notification_type"] == "TEST_EVENT"]) == 1
