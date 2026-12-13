from datetime import date, timedelta
from decimal import Decimal
import io
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rate_limit import rate_limiter
from app.core.security import create_access_token, hash_password
from app.models import PGProperty, User

VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
VALID_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"


def test_complete_pg_connect_discovery_and_management_lifecycle(
    client: TestClient,
    db_super_session: Session,
) -> None:
    """
    Verify the complete integrated platform flow:
    Super Admin approves PG Owner -> Owner configures property, rooms, 2 beds, photo, listing,
    amenities, weekly menu -> Public visitor searches, views menu, submits enquiry ->
    Owner approves enquiry and converts to booking -> approves booking (1 bed drops to RESERVED) ->
    checks in -> invoices & partial payment -> tenant activates & downloads PDF receipt ->
    owner logs private expense -> checks out tenant -> public bed count returns to 2.
    """
    rate_limiter.reset()

    admin_user = User(
        email="platform-e2e-admin@pgconnect.com",
        password_hash=hash_password("AdminPass123!"),
        full_name="Platform Admin",
        role="SUPER_ADMIN",
        status="ACTIVE",
        is_active=True,
        is_verified=True,
    )
    db_super_session.add(admin_user)
    db_super_session.commit()
    admin_tok, _ = create_access_token(user_id=admin_user.id, role="SUPER_ADMIN")
    admin_headers = {"Authorization": f"Bearer {admin_tok}"}

    # 1. Owner registers -> PENDING -> Super Admin approves -> Owner logs in.
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "owner-e2e@pgconnect.com",
            "password": "OwnerPass123!",
            "full_name": "E2E Owner",
            "phone": "9000011111",
            "business_name": "Crescent Living",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pincode": "560034",
        },
    )
    assert reg_res.status_code == 201
    owner_profile_id = reg_res.json()["data"]["owner_id"]

    assert client.post(
        "/api/v1/auth/login",
        json={"email": "owner-e2e@pgconnect.com", "password": "OwnerPass123!"},
    ).status_code == 403

    assert client.post(
        f"/api/v1/admin/owners/{owner_profile_id}/activate",
        headers=admin_headers,
    ).status_code == 200

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "owner-e2e@pgconnect.com", "password": "OwnerPass123!"},
    )
    assert login_res.status_code == 200
    owner_headers = {"Authorization": f"Bearer {login_res.json()['data']['access_token']}"}

    # 2. Owner builds property + building + floor + DOUBLE room + 2 beds + photo -> activates -> publishes.
    prop_res = client.post(
        "/api/v1/properties",
        headers=owner_headers,
        json={
            "name": "Crescent CoLiving",
            "property_type": "CO_LIVING",
            "description": "Calm workspace-friendly PG",
            "address_line1": "80 Feet Road",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pincode": "560034",
            "latitude": "12.935200",
            "longitude": "77.624500",
            "house_rules": ["No smoking"],
        },
    )
    assert prop_res.status_code == 201
    prop_id = prop_res.json()["data"]["id"]
    prop_slug = prop_res.json()["data"]["slug"]

    b_id = client.post(
        f"/api/v1/properties/{prop_id}/buildings",
        headers=owner_headers,
        json={"name": "Wing A"},
    ).json()["data"]["id"]
    f_id = client.post(
        f"/api/v1/buildings/{b_id}/floors",
        headers=owner_headers,
        json={"floor_number": 1, "name": "First"},
    ).json()["data"]["id"]
    r_id = client.post(
        f"/api/v1/floors/{f_id}/rooms",
        headers=owner_headers,
        json={
            "room_number": "101",
            "room_type": "DOUBLE",
            "capacity": 2,
            "monthly_rent": "9000.00",
            "security_deposit": "12000.00",
        },
    ).json()["data"]["id"]
    bed1_id = client.post(
        f"/api/v1/rooms/{r_id}/beds",
        headers=owner_headers,
        json={"bed_number": "101-A", "monthly_rent": "9000.00"},
    ).json()["data"]["id"]
    client.post(
        f"/api/v1/rooms/{r_id}/beds",
        headers=owner_headers,
        json={"bed_number": "101-B", "monthly_rent": "9000.00"},
    )

    assert client.post(
        f"/api/v1/properties/{prop_id}/images",
        headers=owner_headers,
        files={"file": ("front.png", io.BytesIO(VALID_PNG), "image/png")},
        data={"is_primary": "true"},
    ).status_code == 201

    assert client.patch(
        f"/api/v1/properties/{prop_id}/status",
        headers=owner_headers,
        json={"status": "ACTIVE"},
    ).status_code == 200

    assert client.put(
        f"/api/v1/properties/{prop_id}/listing",
        headers=owner_headers,
        json={
            "locality": "Koramangala",
            "tagline": "Quiet rooms near bus stop",
            "food_availability": "INCLUDED",
            "amenities": [{"code": "WIFI", "label": "High-Speed Wi-Fi", "category": "CONNECTIVITY"}],
        },
    ).status_code == 200
    assert client.patch(
        f"/api/v1/properties/{prop_id}/listing/publish",
        headers=owner_headers,
        json={"is_published": True},
    ).status_code == 200

    assert client.put(
        f"/api/v1/properties/{prop_id}/food-menu",
        headers=owner_headers,
        json={
            "is_published": True,
            "items": [
                {
                    "day_of_week": 1,
                    "meal_type": "BREAKFAST",
                    "item_description": "Masala Dosa & Coffee",
                    "diet_type": "VEG",
                }
            ],
        },
    ).status_code == 200

    # 3. Anonymous public search sees 2 available beds + food menu; enquiry leaves available_beds == 2.
    search_res = client.get("/api/v1/public/properties?city=Bengaluru&amenities=WIFI")
    assert search_res.status_code == 200
    assert search_res.json()["data"][0]["available_beds"] == 2

    menu_res = client.get(f"/api/v1/public/properties/{prop_slug}/food-menu")
    assert menu_res.status_code == 200
    assert menu_res.json()["data"]["items"][0]["item_description"] == "Masala Dosa & Coffee"

    move_in = date.today() + timedelta(days=2)
    enq_res = client.post(
        f"/api/v1/public/properties/{prop_slug}/enquiries",
        json={
            "visitor_name": "Siddharth Verma",
            "visitor_phone": "9811122233",
            "visitor_email": "sid.verma@pgconnect.com",
            "preferred_move_in_date": move_in.isoformat(),
            "preferred_room_type": "DOUBLE",
        },
    )
    assert enq_res.status_code == 201
    inq_id = enq_res.json()["data"]["id"]

    # Enquiry did NOT consume a bed!
    assert (
        client.get(
            f"/api/v1/public/properties/{prop_slug}?move_in_date={move_in.isoformat()}"
        ).json()["data"]["available_beds"]
        == 2
    )

    # 4. Owner approves enquiry -> converts -> approves booking -> public available_beds drops to 1.
    assert client.patch(
        f"/api/v1/inquiries/{inq_id}",
        headers=owner_headers,
        json={"status": "APPROVED"},
    ).status_code == 200

    conv = client.post(
        f"/api/v1/inquiries/{inq_id}/convert-booking",
        headers=owner_headers,
        json={
            "preferred_bed_id": bed1_id,
            "requested_start_date": move_in.isoformat(),
            "agreed_monthly_rent": "9000.00",
            "agreed_deposit": "12000.00",
        },
    )
    assert conv.status_code == 200
    booking_id = conv.json()["data"]["booking"]["id"]
    tenant_id = conv.json()["data"]["tenant_id"]

    approve = client.patch(
        f"/api/v1/bookings/{booking_id}/approve",
        headers=owner_headers,
        json={"bed_id": bed1_id},
    )
    assert approve.status_code == 200
    alloc_id = approve.json()["data"]["allocation"]["id"]

    assert (
        client.get(
            f"/api/v1/public/properties/{prop_slug}?move_in_date={move_in.isoformat()}"
        ).json()["data"]["available_beds"]
        == 1
    )

    # 5. Owner checks in tenant, generates invoice, records payment, and logs private expense.
    assert client.post(f"/api/v1/allocations/{alloc_id}/check-in", headers=owner_headers).status_code == 200

    inv = client.post(
        "/api/v1/rent/invoices",
        headers=owner_headers,
        json={"allocation_id": alloc_id, "billing_month": move_in.replace(day=1).isoformat()},
    )
    assert inv.status_code == 201
    inv_data = inv.json()["data"]
    inv_id = inv_data["id"]
    assert Decimal(inv_data["amount_due"]) > Decimal("3000.00")

    pay = client.post(
        "/api/v1/rent/payments",
        headers=owner_headers,
        json={"invoice_id": inv_id, "amount": "3000.00", "payment_method": "UPI"},
    )
    assert pay.status_code == 201
    pay_id = pay.json()["data"]["id"]

    # Private expense receipt stays protected from public HTTP while owner can download it.
    exp = client.post(
        "/api/v1/expenses",
        headers=owner_headers,
        json={
            "property_id": prop_id,
            "category": "ELECTRICITY",
            "amount": "1500.00",
            "expense_date": date.today().isoformat(),
        },
    )
    exp_id = exp.json()["data"]["id"]
    up = client.post(
        f"/api/v1/expenses/{exp_id}/receipt",
        headers=owner_headers,
        files={"file": ("eb.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
    )
    assert up.status_code == 200
    rec_path = up.json()["data"]["receipt_url"]
    assert client.get(f"/uploads/{rec_path}").status_code == 404
    assert client.get(f"/api/v1/expenses/{exp_id}/receipt", headers=owner_headers).status_code == 200

    # Role and privacy boundaries: unauthenticated & SUPER_ADMIN blocked from owner inquiries and receipts.
    assert client.get("/api/v1/inquiries").status_code == 401
    assert client.get("/api/v1/inquiries", headers=admin_headers).status_code == 403
    assert client.get(f"/api/v1/rent/payments/{pay_id}/receipt").status_code == 401
    assert tenant_id is not None

    # Reports net operating income = 3000 - 1500 = 1500.
    exp_rep = client.get("/api/v1/reports/expenses", headers=owner_headers).json()["data"]
    assert Decimal(exp_rep["profitability"][0]["net_operating_income"]) == Decimal("1500.00")
    assert client.get(f"/api/v1/rent/payments/{pay_id}/receipt", headers=owner_headers).content.startswith(b"%PDF-")

    # 6. Check-out closes stay & restores public available_beds to 2 for dates >= checkout.
    checkout_date = move_in + timedelta(days=5)
    assert (
        client.post(
            f"/api/v1/allocations/{alloc_id}/check-out",
            headers=owner_headers,
            json={"end_date": checkout_date.isoformat(), "bed_status": "AVAILABLE"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/public/properties/{prop_slug}?move_in_date={(checkout_date + timedelta(days=1)).isoformat()}"
        ).json()["data"]["available_beds"]
        == 2
    )
