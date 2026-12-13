from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import create_access_token
from app.database.connection import get_db
from app.database.rls import clear_rls_context
from app.main import create_app
from app.models import BedAllocation, PGProperty, RentInvoice
from tests.conftest import seed_owner_hierarchy


def _setup_active_stay(
    db_super_session: Session,
    *,
    prefix: str,
    start_date: date = date(2026, 1, 1),
    end_date: date | None = None,
) -> tuple[dict[str, uuid.UUID], uuid.UUID]:
    ids = seed_owner_hierarchy(db_super_session, email_prefix=prefix, slug=f"{prefix}-pg")
    prop = db_super_session.get(PGProperty, ids["property_id"])
    assert prop is not None
    prop.status = "ACTIVE"

    alloc = BedAllocation(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        bed_id=ids["bed_id"],
        start_date=start_date,
        end_date=end_date,
        monthly_rent=Decimal("10000.00"),
        status="ACTIVE",
        checked_in_at=datetime.now(timezone.utc),
        checked_in_by=ids["owner_user_id"],
    )
    db_super_session.add(alloc)
    db_super_session.commit()
    return ids, alloc.id


def test_prorated_invoice_idempotent_generator_payments_refunds_adjustments_and_pdf(
    client: TestClient,
    db_super_session: Session,
) -> None:
    # Mid-month start (Jan 16 in 31-day Jan = 16/31 * 10000 = 5161.29)
    ids, alloc_id = _setup_active_stay(db_super_session, prefix="p5_a", start_date=date(2026, 1, 16))
    other_ids, _ = _setup_active_stay(db_super_session, prefix="p5_b", start_date=date(2026, 1, 1))

    tok_a, _ = create_access_token(user_id=ids["owner_user_id"], role="PG_OWNER", owner_id=ids["owner_id"])
    tok_b, _ = create_access_token(user_id=other_ids["owner_user_id"], role="PG_OWNER", owner_id=other_ids["owner_id"])
    ten_a_tok, _ = create_access_token(user_id=ids["tenant_user_id"], role="TENANT", tenant_id=ids["tenant_id"])
    ten_b_tok, _ = create_access_token(user_id=other_ids["tenant_user_id"], role="TENANT", tenant_id=other_ids["tenant_id"])

    headers_a = {"Authorization": f"Bearer {tok_a}"}
    headers_b = {"Authorization": f"Bearer {tok_b}"}

    # Bulk generator for 2026-01 creates prorated invoice, second run is idempotent (0 generated, 1 skipped).
    gen1 = client.post(
        "/api/v1/rent/invoices/generate",
        headers=headers_a,
        json={"billing_month": "2026-01-01"},
    )
    assert gen1.status_code == 200
    assert gen1.json()["data"]["generated_count"] == 1
    inv = gen1.json()["data"]["invoices"][0]
    inv_id = inv["id"]
    assert Decimal(inv["amount_due"]) == Decimal("5161.29")
    assert inv["status"] == "PENDING"

    gen2 = client.post(
        "/api/v1/rent/invoices/generate",
        headers=headers_a,
        json={"billing_month": "2026-01-01"},
    )
    assert gen2.status_code == 200
    assert gen2.json()["data"]["generated_count"] == 0
    assert gen2.json()["data"]["skipped_count"] == 1

    # Duplicate manual invoice for same month rejected (409).
    dup_man = client.post(
        "/api/v1/rent/invoices",
        headers=headers_a,
        json={"allocation_id": str(alloc_id), "billing_month": "2026-01-01"},
    )
    assert dup_man.status_code == 409

    # Negative/zero payment rejected (422).
    assert client.post(
        "/api/v1/rent/payments",
        headers=headers_a,
        json={"invoice_id": inv_id, "amount": "0.00", "payment_method": "UPI"},
    ).status_code == 422

    # Partial payment (3000.00) moves PENDING -> PARTIAL.
    p1 = client.post(
        "/api/v1/rent/payments",
        headers=headers_a,
        json={"invoice_id": inv_id, "amount": "3000.00", "payment_method": "UPI"},
    )
    assert p1.status_code == 201
    p1_id = p1.json()["data"]["id"]
    assert p1.json()["data"]["receipt_number"] == "RCP-000001"

    inv_after_p1 = client.get(f"/api/v1/rent/invoices/{inv_id}", headers=headers_a).json()["data"]
    assert inv_after_p1["status"] == "PARTIAL"
    assert Decimal(inv_after_p1["balance_due"]) == Decimal("2161.29")

    # Overpayment rejected (422).
    over = client.post(
        "/api/v1/rent/payments",
        headers=headers_a,
        json={"invoice_id": inv_id, "amount": "3000.00", "payment_method": "CASH"},
    )
    assert over.status_code == 422

    # Remaining payment (2161.29) moves PARTIAL -> PAID with receipt RCP-000002.
    p2 = client.post(
        "/api/v1/rent/payments",
        headers=headers_a,
        json={"invoice_id": inv_id, "amount": "2161.29", "payment_method": "BANK_TRANSFER"},
    )
    assert p2.status_code == 201
    assert p2.json()["data"]["receipt_number"] == "RCP-000002"
    inv_paid = client.get(f"/api/v1/rent/invoices/{inv_id}", headers=headers_a).json()["data"]
    assert inv_paid["status"] == "PAID"
    assert Decimal(inv_paid["balance_due"]) == Decimal("0.00")

    # Refund 500.00 against p2 reconciles invoice back to PARTIAL with balance 500.00!
    ref = client.post(
        f"/api/v1/rent/payments/{p2.json()['data']['id']}/refunds",
        headers=headers_a,
        json={"amount": "500.00", "reason": "Adjustment after meter reading"},
    )
    assert ref.status_code == 201
    inv_after_ref = client.get(f"/api/v1/rent/invoices/{inv_id}", headers=headers_a).json()["data"]
    assert inv_after_ref["status"] == "PARTIAL"
    assert Decimal(inv_after_ref["balance_due"]) == Decimal("500.00")

    # Discount adjustment of 500.00 settles invoice back to PAID!
    adj = client.post(
        f"/api/v1/rent/invoices/{inv_id}/adjustments",
        headers=headers_a,
        json={"adjustment_type": "DISCOUNT", "amount": "500.00", "reason": "Waived difference"},
    )
    assert adj.status_code == 200
    assert adj.json()["data"]["status"] == "PAID"
    assert Decimal(adj.json()["data"]["balance_due"]) == Decimal("0.00")

    # Download PDF receipt works for Owner A and Tenant A, returns 404 for Owner B and Tenant B!
    pdf_owner = client.get(f"/api/v1/rent/payments/{p1_id}/receipt", headers=headers_a)
    assert pdf_owner.status_code == 200
    assert pdf_owner.headers["content-type"] == "application/pdf"
    assert pdf_owner.content.startswith(b"%PDF-")

    pdf_tenant_a = client.get(
        f"/api/v1/rent/payments/{p1_id}/receipt",
        headers={"Authorization": f"Bearer {ten_a_tok}"},
    )
    assert pdf_tenant_a.status_code == 200

    assert (
        client.get(
            f"/api/v1/rent/payments/{p1_id}/receipt",
            headers={"Authorization": f"Bearer {ten_b_tok}"},
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/rent/payments/{p1_id}/receipt", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/rent/invoices/{inv_id}", headers=headers_b).status_code == 404


def test_concurrent_payments_and_receipt_numbers_safe(
    db_super_session: Session,
    app_engine,
) -> None:
    ids, alloc_id = _setup_active_stay(db_super_session, prefix="p5_conc", start_date=date(2026, 2, 1))
    inv = RentInvoice(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        allocation_id=alloc_id,
        invoice_number="INV-CONC-1",
        billing_month=date(2026, 2, 1),
        billing_period_start=date(2026, 2, 1),
        billing_period_end=date(2026, 3, 1),
        due_date=date(2026, 2, 5),
        amount_due=Decimal("10000.00"),
        status="PENDING",
    )
    db_super_session.add(inv)
    db_super_session.commit()

    tok_a, _ = create_access_token(user_id=ids["owner_user_id"], role="PG_OWNER", owner_id=ids["owner_id"])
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

    # Two concurrent 7000 payments against one 10000 invoice: only ONE can succeed!
    def _pay(_idx: int) -> int:
        with TestClient(app) as tc:
            res = tc.post(
                "/api/v1/rent/payments",
                headers=headers_a,
                json={"invoice_id": str(inv.id), "amount": "7000.00", "payment_method": "UPI"},
            )
            return res.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(_pay, [1, 2]))

    assert sorted(statuses) == [201, 422]

    # Concurrent partial payments of 1000 each on a second invoice get unique sequential receipt numbers.
    inv2 = RentInvoice(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        allocation_id=alloc_id,
        invoice_number="INV-CONC-2",
        billing_month=date(2026, 3, 1),
        billing_period_start=date(2026, 3, 1),
        billing_period_end=date(2026, 4, 1),
        due_date=date(2026, 3, 5),
        amount_due=Decimal("10000.00"),
        status="PENDING",
    )
    db_super_session.add(inv2)
    db_super_session.commit()

    def _pay_small(_idx: int) -> str:
        with TestClient(app) as tc:
            res = tc.post(
                "/api/v1/rent/payments",
                headers=headers_a,
                json={"invoice_id": str(inv2.id), "amount": "1000.00", "payment_method": "CASH"},
            )
            assert res.status_code == 201
            return str(res.json()["data"]["receipt_number"])

    with ThreadPoolExecutor(max_workers=3) as pool:
        receipts = list(pool.map(_pay_small, [1, 2, 3]))

    assert len(set(receipts)) == 3
