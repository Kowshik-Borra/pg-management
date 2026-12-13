from datetime import date, datetime, timezone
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
