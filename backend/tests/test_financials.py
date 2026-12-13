from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    BedAllocation,
    Deposit,
    DepositTransaction,
    PaymentAllocation,
    PaymentRefund,
    RentInvoice,
    RentPayment,
)
from app.utils.db_helpers import get_deposit_balance
from tests.conftest import seed_owner_hierarchy


def _create_active_allocation(session: Session, ids: dict) -> BedAllocation:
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
    session.add(alloc)
    session.commit()
    return alloc


def test_duplicate_invoice_prevention(db_super_session: Session) -> None:
    ids = seed_owner_hierarchy(db_super_session, email_prefix="inv", slug="inv-pg")
    alloc = _create_active_allocation(db_super_session, ids)

    inv1 = RentInvoice(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        allocation_id=alloc.id,
        invoice_number="INV-2026-001",
        billing_period_start=date(2026, 1, 1),
        billing_period_end=date(2026, 2, 1),
        due_date=date(2026, 1, 5),
        amount_due=Decimal("10000.00"),
    )
    db_super_session.add(inv1)
    db_super_session.commit()

    # Same allocation + same billing period must fail.
    inv_dup = RentInvoice(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        allocation_id=alloc.id,
        invoice_number="INV-2026-002",
        billing_period_start=date(2026, 1, 1),
        billing_period_end=date(2026, 2, 1),
        due_date=date(2026, 1, 5),
        amount_due=Decimal("10000.00"),
    )
    db_super_session.add(inv_dup)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()


def test_partial_payments_multi_invoice_split_and_void_reversal(db_super_session: Session) -> None:
    ids = seed_owner_hierarchy(db_super_session, email_prefix="pay", slug="pay-pg")
    alloc = _create_active_allocation(db_super_session, ids)

    inv1 = RentInvoice(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        allocation_id=alloc.id,
        invoice_number="INV-001",
        billing_period_start=date(2026, 1, 1),
        billing_period_end=date(2026, 2, 1),
        due_date=date(2026, 1, 5),
        amount_due=Decimal("10000.00"),
    )
    inv2 = RentInvoice(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        allocation_id=alloc.id,
        invoice_number="INV-002",
        billing_period_start=date(2026, 2, 1),
        billing_period_end=date(2026, 3, 1),
        due_date=date(2026, 2, 5),
        amount_due=Decimal("10000.00"),
    )
    payment = RentPayment(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        payment_reference="UPI-1001",
        amount=Decimal("14000.00"),
        payment_method="UPI",
        status="COMPLETED",
    )
    db_super_session.add_all([inv1, inv2, payment])
    db_super_session.commit()

    # Allocate 10,000 to inv1 (PAID) and 4,000 to inv2 (PARTIALLY_PAID).
    pa1 = PaymentAllocation(
        owner_id=ids["owner_id"],
        tenant_id=ids["tenant_id"],
        payment_id=payment.id,
        invoice_id=inv1.id,
        amount=Decimal("10000.00"),
    )
    pa2 = PaymentAllocation(
        owner_id=ids["owner_id"],
        tenant_id=ids["tenant_id"],
        payment_id=payment.id,
        invoice_id=inv2.id,
        amount=Decimal("4000.00"),
    )
    db_super_session.add_all([pa1, pa2])
    db_super_session.commit()

    db_super_session.refresh(inv1)
    db_super_session.refresh(inv2)
    db_super_session.refresh(payment)
    assert inv1.status == "PAID"
    assert inv1.balance_due == Decimal("0.00")
    assert inv2.status == "PARTIALLY_PAID"
    assert inv2.amount_paid == Decimal("4000.00")
    assert inv2.balance_due == Decimal("6000.00")
    assert payment.allocated_amount == Decimal("14000.00")

    # Completed payment cannot be physically deleted.
    db_super_session.delete(payment)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()

    # Voiding payment reverses its allocations transactionally.
    payment.status = "VOIDED"
    payment.voided_at = datetime.now(timezone.utc)
    payment.void_reason = "Bounced transfer"
    db_super_session.commit()

    db_super_session.refresh(inv1)
    db_super_session.refresh(inv2)
    db_super_session.refresh(payment)
    assert inv1.amount_paid == Decimal("0.00")
    assert inv1.balance_due == Decimal("10000.00")
    assert inv1.status == "ISSUED"
    assert inv2.amount_paid == Decimal("0.00")
    assert inv2.status == "ISSUED"
    assert payment.allocated_amount == Decimal("0.00")


def test_payment_allocation_and_refund_limits(db_super_session: Session) -> None:
    ids = seed_owner_hierarchy(db_super_session, email_prefix="lim", slug="lim-pg")
    alloc = _create_active_allocation(db_super_session, ids)

    inv = RentInvoice(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        allocation_id=alloc.id,
        invoice_number="INV-LIM-1",
        billing_period_start=date(2026, 1, 1),
        billing_period_end=date(2026, 2, 1),
        due_date=date(2026, 1, 5),
        amount_due=Decimal("5000.00"),
    )
    payment = RentPayment(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        payment_reference="CASH-LIM-1",
        amount=Decimal("8000.00"),
        payment_method="CASH",
        status="COMPLETED",
    )
    db_super_session.add_all([inv, payment])
    db_super_session.commit()

    # Over-allocating invoice (> 5000) fails so invoice balance never becomes negative.
    over_alloc = PaymentAllocation(
        owner_id=ids["owner_id"],
        tenant_id=ids["tenant_id"],
        payment_id=payment.id,
        invoice_id=inv.id,
        amount=Decimal("6000.00"),
    )
    db_super_session.add(over_alloc)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()

    # Allocate 5000 properly; 3000 remains unallocated & refundable.
    valid_alloc = PaymentAllocation(
        owner_id=ids["owner_id"],
        tenant_id=ids["tenant_id"],
        payment_id=payment.id,
        invoice_id=inv.id,
        amount=Decimal("5000.00"),
    )
    db_super_session.add(valid_alloc)
    db_super_session.commit()

    # Refund exceeding remaining refundable 3000 fails.
    excess_refund = PaymentRefund(
        owner_id=ids["owner_id"],
        tenant_id=ids["tenant_id"],
        payment_id=payment.id,
        amount=Decimal("4000.00"),
        reason="Too large",
    )
    db_super_session.add(excess_refund)
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()

    # Valid refund of 3000 succeeds.
    valid_refund = PaymentRefund(
        owner_id=ids["owner_id"],
        tenant_id=ids["tenant_id"],
        payment_id=payment.id,
        amount=Decimal("3000.00"),
        reason="Excess payment returned",
    )
    db_super_session.add(valid_refund)
    db_super_session.commit()

    db_super_session.refresh(payment)
    assert payment.refunded_amount == Decimal("3000.00")
    assert payment.status == "PARTIALLY_REFUNDED"


def test_deposit_ledger_balance_and_over_refund_prevention(db_super_session: Session) -> None:
    ids = seed_owner_hierarchy(db_super_session, email_prefix="dep", slug="dep-pg")
    alloc = _create_active_allocation(db_super_session, ids)

    deposit = Deposit(
        owner_id=ids["owner_id"],
        property_id=ids["property_id"],
        tenant_id=ids["tenant_id"],
        allocation_id=alloc.id,
        agreed_amount=Decimal("15000.00"),
    )
    db_super_session.add(deposit)
    db_super_session.commit()

    db_super_session.add(
        DepositTransaction(
            owner_id=ids["owner_id"],
            deposit_id=deposit.id,
            tenant_id=ids["tenant_id"],
            txn_type="COLLECTION",
            amount=Decimal("15000.00"),
        )
    )
    db_super_session.commit()
    assert get_deposit_balance(db_super_session, deposit.id) == Decimal("15000.00")

    db_super_session.add(
        DepositTransaction(
            owner_id=ids["owner_id"],
            deposit_id=deposit.id,
            tenant_id=ids["tenant_id"],
            txn_type="DEDUCTION",
            amount=Decimal("2500.00"),
            notes="Painting charges",
        )
    )
    db_super_session.commit()
    assert get_deposit_balance(db_super_session, deposit.id) == Decimal("12500.00")

    # Refund exceeding available 12,500 fails.
    db_super_session.add(
        DepositTransaction(
            owner_id=ids["owner_id"],
            deposit_id=deposit.id,
            tenant_id=ids["tenant_id"],
            txn_type="REFUND",
            amount=Decimal("13000.00"),
        )
    )
    with pytest.raises(IntegrityError):
        db_super_session.commit()
    db_super_session.rollback()

    # Refund of exact available 12,500 settles deposit to 0.00.
    db_super_session.add(
        DepositTransaction(
            owner_id=ids["owner_id"],
            deposit_id=deposit.id,
            tenant_id=ids["tenant_id"],
            txn_type="REFUND",
            amount=Decimal("12500.00"),
        )
    )
    db_super_session.commit()
    db_super_session.refresh(deposit)
    assert get_deposit_balance(db_super_session, deposit.id) == Decimal("0.00")
    assert deposit.status == "SETTLED"
