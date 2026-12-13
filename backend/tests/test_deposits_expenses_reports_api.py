from datetime import date, datetime, timezone
from decimal import Decimal
import io

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import BedAllocation, PGProperty, RentInvoice
from tests.conftest import seed_owner_hierarchy

VALID_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"


def test_deposits_expenses_reports_excel_and_isolation(
    client: TestClient,
    db_super_session: Session,
) -> None:
    ids = seed_owner_hierarchy(db_super_session, email_prefix="p5_rep_a", slug="p5-rep-a")
    ids_b = seed_owner_hierarchy(db_super_session, email_prefix="p5_rep_b", slug="p5-rep-b")

    prop = db_super_session.get(PGProperty, ids["property_id"])
    assert prop is not None
    prop.status = "ACTIVE"

    alloc = BedAllocation(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        bed_id=ids["bed_id"],
        start_date=date(2026, 1, 1),
        monthly_rent=Decimal("10000.00"),
        status="ACTIVE",
        checked_in_at=datetime.now(timezone.utc),
        checked_in_by=ids["owner_user_id"],
    )
    db_super_session.add(alloc)
    db_super_session.flush()

    inv = RentInvoice(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        allocation_id=alloc.id,
        invoice_number="INV-REP-1",
        billing_month=date(2026, 1, 1),
        billing_period_start=date(2026, 1, 1),
        billing_period_end=date(2026, 2, 1),
        due_date=date(2026, 1, 5),
        amount_due=Decimal("10000.00"),
        status="PENDING",
    )
    db_super_session.add(inv)
    db_super_session.commit()

    tok_a, _ = create_access_token(user_id=ids["owner_user_id"], role="PG_OWNER", owner_id=ids["owner_id"])
    tok_b, _ = create_access_token(user_id=ids_b["owner_user_id"], role="PG_OWNER", owner_id=ids_b["owner_id"])
    headers_a = {"Authorization": f"Bearer {tok_a}"}
    headers_b = {"Authorization": f"Bearer {tok_b}"}

    # 1. Deposit lifecycle: collect 15000, deduct 2000 -> balance 13000.
    dep_res = client.post(
        "/api/v1/deposits",
        headers=headers_a,
        json={"allocation_id": str(alloc.id), "agreed_amount": "15000.00", "collected_amount": "15000.00"},
    )
    assert dep_res.status_code == 201
    dep_id = dep_res.json()["data"]["id"]
    assert Decimal(dep_res.json()["data"]["current_balance"]) == Decimal("15000.00")

    ded_res = client.post(
        f"/api/v1/deposits/{dep_id}/deductions",
        headers=headers_a,
        json={"amount": "2000.00", "reason": "Damaged study lamp"},
    )
    assert ded_res.status_code == 201

    # Refund blocked while allocation is ACTIVE without override.
    assert (
        client.post(
            f"/api/v1/deposits/{dep_id}/refunds",
            headers=headers_a,
            json={"amount": "5000.00", "reason": "Early refund"},
        ).status_code
        == 409
    )

    # Refund exceeding balance (13000) rejected even with override.
    assert (
        client.post(
            f"/api/v1/deposits/{dep_id}/refunds",
            headers=headers_a,
            json={"amount": "14000.00", "reason": "Override", "override_active_stay": True},
        ).status_code
        == 422
    )

    # Valid override refund of 13000 succeeds and settles balance to 0.
    ok_ref = client.post(
        f"/api/v1/deposits/{dep_id}/refunds",
        headers=headers_a,
        json={"amount": "13000.00", "reason": "Owner approved early release", "override_active_stay": True},
    )
    assert ok_ref.status_code == 201
    assert len(client.get(f"/api/v1/deposits/{dep_id}/transactions", headers=headers_a).json()["data"]) == 3

    # Owner B gets 404 on Owner A's deposit.
    assert client.get(f"/api/v1/deposits/{dep_id}/transactions", headers=headers_b).status_code == 404

    # 2. Record partial rent payment of 6500.50 -> collected=6500.50, outstanding=3499.50.
    pay_res = client.post(
        "/api/v1/rent/payments",
        headers=headers_a,
        json={"invoice_id": str(inv.id), "amount": "6500.50", "payment_method": "UPI"},
    )
    assert pay_res.status_code == 201

    # 3. Record two expenses (one kept: 1200.25, one soft-voided: 500.00) + upload PDF receipt.
    e1 = client.post(
        "/api/v1/expenses",
        headers=headers_a,
        json={
            "property_id": str(ids["property_id"]),
            "category": "ELECTRICITY",
            "amount": "1200.25",
            "expense_date": "2026-01-15",
            "description": "EB Bill",
        },
    )
    assert e1.status_code == 201
    e1_id = e1.json()["data"]["id"]

    rec_up = client.post(
        f"/api/v1/expenses/{e1_id}/receipt",
        headers=headers_a,
        files={"file": ("bill.pdf", io.BytesIO(VALID_PDF), "application/pdf")},
    )
    assert rec_up.status_code == 200
    rec_ref = rec_up.json()["data"]["receipt_url"]
    assert rec_ref.endswith(".pdf")
    assert rec_ref.startswith("_private/")

    # Private expense receipts must NOT be publicly accessible, and must obey owner isolation.
    assert client.get(f"/uploads/{rec_ref}").status_code == 404
    assert client.get(f"/api/v1/expenses/{e1_id}/receipt").status_code == 401
    assert client.get(f"/api/v1/expenses/{e1_id}/receipt", headers=headers_b).status_code == 404
    dl_a = client.get(f"/api/v1/expenses/{e1_id}/receipt", headers=headers_a)
    assert dl_a.status_code == 200
    assert dl_a.content == VALID_PDF

    e2 = client.post(
        "/api/v1/expenses",
        headers=headers_a,
        json={
            "property_id": str(ids["property_id"]),
            "category": "WATER",
            "amount": "500.00",
            "expense_date": "2026-01-18",
        },
    )
    e2_id = e2.json()["data"]["id"]
    assert client.post(f"/api/v1/expenses/{e2_id}/void", headers=headers_a, json={"reason": "Entered twice"}).status_code == 200

    # 4. Reports match exact paisa!
    rev_rep = client.get("/api/v1/reports/revenue", headers=headers_a).json()["data"]
    assert Decimal(rev_rep["total_billed"]) == Decimal("10000.00")
    assert Decimal(rev_rep["total_collected"]) == Decimal("6500.50")
    assert Decimal(rev_rep["total_outstanding"]) == Decimal("3499.50")

    exp_rep = client.get("/api/v1/reports/expenses", headers=headers_a).json()["data"]
    assert Decimal(exp_rep["total_expenses"]) == Decimal("1200.25")
    prof = exp_rep["profitability"][0]
    assert Decimal(prof["collected_revenue"]) == Decimal("6500.50")
    assert Decimal(prof["total_expenses"]) == Decimal("1200.25")
    assert Decimal(prof["net_operating_income"]) == Decimal("5300.25")

    # Excel export returns valid .xlsx bytes (PK zip header).
    xlsx_res = client.get("/api/v1/reports/export", headers=headers_a)
    assert xlsx_res.status_code == 200
    assert xlsx_res.content.startswith(b"PK\x03\x04")

    # Owner B gets 404 when querying Owner A's property_id in reports or expenses.
    assert client.get(f"/api/v1/reports/revenue?property_id={ids['property_id']}", headers=headers_b).status_code == 404
    assert client.post(f"/api/v1/expenses/{e1_id}/void", headers=headers_b, json={"reason": "Cross-owner void attempt"}).status_code == 404
