from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.models import Bed, BedAllocation, Expense, PGProperty, RentInvoice, RentPayment, User
from tests.conftest import seed_owner_hierarchy


def test_dashboards_role_isolation_metrics_and_refresh_cookie(
    client: TestClient,
    db_super_session: Session,
) -> None:
    ids_a = seed_owner_hierarchy(db_super_session, email_prefix="dash_a", slug="dash-a")
    ids_b = seed_owner_hierarchy(db_super_session, email_prefix="dash_b", slug="dash-b")

    prop_a = db_super_session.get(PGProperty, ids_a["property_id"])
    assert prop_a is not None
    prop_a.status = "ACTIVE"
    bed_a = db_super_session.get(Bed, ids_a["bed_id"])
    assert bed_a is not None
    bed_a.status = "OCCUPIED"

    today = date.today()
    month_start = today.replace(day=1)

    alloc_a = BedAllocation(
        owner_id=ids_a["owner_id"],
        property_id=ids_a["property_id"],
        tenant_id=ids_a["tenant_id"],
        bed_id=ids_a["bed_id"],
        start_date=month_start,
        monthly_rent=Decimal("10000.00"),
        status="ACTIVE",
        checked_in_at=datetime.now(timezone.utc),
        checked_in_by=ids_a["owner_user_id"],
    )
    db_super_session.add(alloc_a)
    db_super_session.flush()

    inv_a = RentInvoice(
        owner_id=ids_a["owner_id"],
        property_id=ids_a["property_id"],
        tenant_id=ids_a["tenant_id"],
        allocation_id=alloc_a.id,
        invoice_number="DASH-INV-1",
        billing_month=month_start,
        billing_period_start=month_start,
        billing_period_end=date(month_start.year + (month_start.month // 12), (month_start.month % 12) + 1, 1),
        due_date=today,
        amount_due=Decimal("10000.00"),
        status="PENDING",
    )
    exp_a = Expense(
        owner_id=ids_a["owner_id"],
        property_id=ids_a["property_id"],
        category="ELECTRICITY",
        amount=Decimal("2000.00"),
        expense_date=today,
    )
    # Give Owner A a known password for cookie login test
    owner_user_a = db_super_session.get(User, ids_a["owner_user_id"])
    assert owner_user_a is not None
    owner_user_a.password_hash = hash_password("DashPass123!")
    db_super_session.add_all([inv_a, exp_a])
    db_super_session.commit()

    owner_a_tok, _ = create_access_token(user_id=ids_a["owner_user_id"], role="PG_OWNER", owner_id=ids_a["owner_id"])
    owner_b_tok, _ = create_access_token(user_id=ids_b["owner_user_id"], role="PG_OWNER", owner_id=ids_b["owner_id"])
    tenant_a_tok, _ = create_access_token(user_id=ids_a["tenant_user_id"], role="TENANT", tenant_id=ids_a["tenant_id"])
    admin_tok, _ = create_access_token(user_id=ids_a["admin_id"], role="SUPER_ADMIN")

    # Record a 6000 payment for Owner A
    pay_res = client.post(
        "/api/v1/rent/payments",
        headers={"Authorization": f"Bearer {owner_a_tok}"},
        json={"invoice_id": str(inv_a.id), "amount": "6000.00", "payment_method": "UPI"},
    )
    assert pay_res.status_code == 201

    # Owner A dashboard reflects exact metrics.
    d_owner_a = client.get("/api/v1/dashboard/owner", headers={"Authorization": f"Bearer {owner_a_tok}"})
    assert d_owner_a.status_code == 200
    oa = d_owner_a.json()["data"]
    assert oa["total_properties"] == 1
    assert oa["active_properties"] == 1
    assert oa["occupied_beds"] == 1
    assert Decimal(oa["occupancy_percentage"]) == Decimal("100.00")
    assert Decimal(oa["monthly_income"]) == Decimal("6000.00")
    assert Decimal(oa["pending_rent"]) == Decimal("4000.00")
    assert Decimal(oa["monthly_expenses"]) == Decimal("2000.00")
    assert Decimal(oa["net_operating_income"]) == Decimal("4000.00")

    # Owner B dashboard is isolated (sees 0 income / 0 expenses).
    d_owner_b = client.get("/api/v1/dashboard/owner", headers={"Authorization": f"Bearer {owner_b_tok}"})
    assert d_owner_b.status_code == 200
    assert Decimal(d_owner_b.json()["data"]["monthly_income"]) == Decimal("0.00")

    # Tenant A dashboard returns own stay, next due invoice, and payment.
    d_ten = client.get("/api/v1/dashboard/tenant", headers={"Authorization": f"Bearer {tenant_a_tok}"})
    assert d_ten.status_code == 200
    td = d_ten.json()["data"]
    assert td["onboarding_state"] == "STAY_ACTIVE"
    assert td["has_tenant_profile"] is True
    assert td["current_stay"]["allocation_id"] == str(alloc_a.id)
    assert td["next_due_invoice"]["id"] == str(inv_a.id)
    assert len(td["recent_payments"]) == 1

    # Admin dashboard & admin/properties work for SUPER_ADMIN only.
    d_adm = client.get("/api/v1/dashboard/admin", headers={"Authorization": f"Bearer {admin_tok}"})
    assert d_adm.status_code == 200
    assert d_adm.json()["data"]["total_owners"] == 2
    assert d_adm.json()["data"]["active_properties"] == 1

    adm_props = client.get("/api/v1/admin/properties", headers={"Authorization": f"Bearer {admin_tok}"})
    assert adm_props.status_code == 200
    assert adm_props.json()["meta"]["total_items"] == 2

    # Cross-role restrictions -> 403.
    assert client.get("/api/v1/dashboard/owner", headers={"Authorization": f"Bearer {tenant_a_tok}"}).status_code == 403
    assert client.get("/api/v1/dashboard/tenant", headers={"Authorization": f"Bearer {owner_a_tok}"}).status_code == 403
    assert client.get("/api/v1/dashboard/admin", headers={"Authorization": f"Bearer {owner_a_tok}"}).status_code == 403

    # HttpOnly cookie refresh & logout flow (no body required when cookie is present).
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": owner_user_a.email, "password": "DashPass123!"},
    )
    assert login_res.status_code == 200
    assert "pgc_refresh_token" in login_res.cookies

    ref_cookie = client.post("/api/v1/auth/refresh")
    assert ref_cookie.status_code == 200
    assert "pgc_refresh_token" in ref_cookie.cookies

    logout_cookie = client.post("/api/v1/auth/logout")
    assert logout_cookie.status_code == 200


def test_unlinked_tenant_onboarding_states_and_strict_receipt_protection(
    client: TestClient,
    db_super_session: Session,
) -> None:
    from app.models import Booking

    # 1. Self-registered tenant with NO linked Tenant row gets HTTP 200 empty responses.
    reg = client.post(
        "/api/v1/auth/register-tenant",
        json={
            "email": "fresh.tenant@example.com",
            "password": "TenantPassword123!",
            "full_name": "Fresh Tenant",
        },
    )
    assert reg.status_code == 201
    fresh_tok = reg.json()["data"]["access_token"]
    fresh_headers = {"Authorization": f"Bearer {fresh_tok}"}

    dash = client.get("/api/v1/dashboard/tenant", headers=fresh_headers)
    assert dash.status_code == 200
    d_data = dash.json()["data"]
    assert d_data["onboarding_state"] == "NOT_LINKED"
    assert d_data["has_tenant_profile"] is False
    assert d_data["current_stay"] is None
    assert d_data["next_due_invoice"] is None
    assert d_data["recent_payments"] == []

    for endpoint in (
        "/api/v1/tenants/me/stays",
        "/api/v1/bookings/me",
        "/api/v1/rent/my-invoices",
        "/api/v1/rent/my-payments",
        "/api/v1/deposits/me",
    ):
        res = client.get(endpoint, headers=fresh_headers)
        assert res.status_code == 200
        assert res.json()["data"] == []

    # Owner routes remain blocked (403) and receipt downloads stay strictly blocked (403 TENANT_SCOPE_REQUIRED).
    assert client.get("/api/v1/dashboard/owner", headers=fresh_headers).status_code == 403
    ids = seed_owner_hierarchy(db_super_session, email_prefix="onb_a", slug="onb-a")
    pay = RentPayment(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        payment_reference="PAY-PROTECT-1",
        receipt_number="RCPT-PROTECT-1",
        amount=Decimal("5000.00"),
        payment_method="UPI",
        status="COMPLETED",
        paid_at=datetime.now(timezone.utc),
    )
    db_super_session.add(pay)
    db_super_session.commit()

    rcpt_unlinked = client.get(f"/api/v1/rent/payments/{pay.id}/receipt", headers=fresh_headers)
    assert rcpt_unlinked.status_code == 403
    assert rcpt_unlinked.json()["error_code"] == "TENANT_SCOPE_REQUIRED"

    # 2. Linked tenant with PENDING booking sees ENQUIRY_PENDING; checked-out allocation sees STAY_COMPLETED.
    ten_tok, _ = create_access_token(
        user_id=ids["tenant_user_id"], role="TENANT", tenant_id=ids["tenant_id"]
    )
    ten_headers = {"Authorization": f"Bearer {ten_tok}"}

    assert client.get("/api/v1/dashboard/tenant", headers=ten_headers).json()["data"]["onboarding_state"] == "NOT_LINKED"

    booking = Booking(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        preferred_bed_id=ids["bed_id"],
        requested_start_date=date.today(),
        agreed_monthly_rent=Decimal("10000.00"),
        agreed_deposit=Decimal("20000.00"),
        status="PENDING",
    )
    db_super_session.add(booking)
    db_super_session.commit()

    assert client.get("/api/v1/dashboard/tenant", headers=ten_headers).json()["data"]["onboarding_state"] == "ENQUIRY_PENDING"

    booking.status = "CONFIRMED"
    db_super_session.flush()
    closed_alloc = BedAllocation(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        bed_id=ids["bed_id"],
        booking_id=booking.id,
        start_date=date.today() - timedelta(days=30),
        end_date=date.today(),
        monthly_rent=Decimal("10000.00"),
        status="CLOSED",
        checked_in_at=datetime.now(timezone.utc) - timedelta(days=30),
        checked_in_by=ids["owner_user_id"],
        checked_out_at=datetime.now(timezone.utc),
        checked_out_by=ids["owner_user_id"],
    )
    db_super_session.add(closed_alloc)
    db_super_session.commit()

    assert client.get("/api/v1/dashboard/tenant", headers=ten_headers).json()["data"]["onboarding_state"] == "STAY_COMPLETED"
