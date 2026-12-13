import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin


class RentInvoice(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Billing-period rent invoice tied to an actual bed allocation."""

    __tablename__ = "rent_invoices"
    __table_args__ = (
        CheckConstraint("billing_period_end > billing_period_start", name="rent_invoices_period"),
        CheckConstraint("amount_due > 0", name="rent_invoices_amount_due"),
        CheckConstraint("amount_paid >= 0 AND amount_paid <= amount_due", name="rent_invoices_amount_paid"),
        CheckConstraint(
            "status IN ('DRAFT', 'ISSUED', 'PENDING', 'PARTIALLY_PAID', 'PARTIAL', 'PAID', 'OVERDUE', 'VOID', 'CANCELLED')",
            name="rent_invoices_status",
        ),
        UniqueConstraint("owner_id", "invoice_number", name="uq_rent_invoices_owner_number"),
        UniqueConstraint("id", "owner_id", "tenant_id", name="uq_rent_invoices_id_owner_tenant"),
        ForeignKeyConstraint(
            ["allocation_id", "owner_id", "property_id", "tenant_id"],
            [
                "bed_allocations.id",
                "bed_allocations.owner_id",
                "bed_allocations.property_id",
                "bed_allocations.tenant_id",
            ],
            name="fk_rent_invoices_allocation",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_rent_invoices_allocation_period",
            "allocation_id",
            "billing_period_start",
            "billing_period_end",
            unique=True,
            postgresql_where=text("status <> 'VOID'"),
        ),
        Index(
            "uq_rent_invoices_allocation_month",
            "allocation_id",
            "billing_month",
            unique=True,
            postgresql_where=text("status NOT IN ('VOID', 'CANCELLED')"),
        ),
        Index("ix_rent_invoices_owner_tenant_status", "owner_id", "tenant_id", "status"),
        Index("ix_rent_invoices_due_date", "due_date"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    allocation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    invoice_number: Mapped[str] = mapped_column(String(50), nullable=False)
    billing_month: Mapped[date | None] = mapped_column(Date, nullable=True)
    billing_period_start: Mapped[date] = mapped_column(Date, nullable=False)
    billing_period_end: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount_due: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    amount_paid: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    balance_due: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        Computed("amount_due - amount_paid", persisted=True),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="ISSUED", server_default="ISSUED"
    )
    notes: Mapped[str | None] = mapped_column(Text)

    allocations: Mapped[list["PaymentAllocation"]] = relationship(
        back_populates="invoice",
        foreign_keys="PaymentAllocation.invoice_id",
    )


class RentPayment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Payment received from a tenant; may be distributed across multiple invoices."""

    __tablename__ = "rent_payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="rent_payments_amount"),
        CheckConstraint("allocated_amount >= 0 AND allocated_amount <= amount", name="rent_payments_allocated"),
        CheckConstraint("refunded_amount >= 0 AND refunded_amount <= amount", name="rent_payments_refunded"),
        CheckConstraint(
            "payment_method IN ('CASH', 'UPI', 'CARD', 'BANK_TRANSFER', 'CHEQUE', 'OTHER')",
            name="rent_payments_method",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'COMPLETED', 'VOIDED', 'REFUNDED', 'PARTIALLY_REFUNDED')",
            name="rent_payments_status",
        ),
        UniqueConstraint("owner_id", "payment_reference", name="uq_rent_payments_owner_reference"),
        UniqueConstraint("owner_id", "receipt_number", name="uq_rent_payments_owner_receipt"),
        UniqueConstraint("id", "owner_id", "tenant_id", name="uq_rent_payments_id_owner_tenant"),
        ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_rent_payments_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "owner_id"],
            ["tenants.id", "tenants.owner_id"],
            name="fk_rent_payments_tenant",
            ondelete="RESTRICT",
        ),
        Index("ix_rent_payments_owner_tenant_status", "owner_id", "tenant_id", "status"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    payment_reference: Mapped[str] = mapped_column(String(100), nullable=False)
    receipt_number: Mapped[str | None] = mapped_column(String(50))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    allocated_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    refunded_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    payment_method: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="COMPLETED", server_default="COMPLETED"
    )
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    void_reason: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )

    allocations: Mapped[list["PaymentAllocation"]] = relationship(
        back_populates="payment",
        foreign_keys="PaymentAllocation.payment_id",
        overlaps="allocations",
    )
    refunds: Mapped[list["PaymentRefund"]] = relationship(
        back_populates="payment",
        foreign_keys="PaymentRefund.payment_id",
    )


class PaymentAllocation(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Allocation linking part or all of a RentPayment to a RentInvoice."""

    __tablename__ = "payment_allocations"
    __table_args__ = (
        CheckConstraint("amount > 0", name="payment_allocations_amount"),
        CheckConstraint("status IN ('APPLIED', 'REVERSED')", name="payment_allocations_status"),
        ForeignKeyConstraint(
            ["payment_id", "owner_id", "tenant_id"],
            ["rent_payments.id", "rent_payments.owner_id", "rent_payments.tenant_id"],
            name="fk_payment_allocations_payment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["invoice_id", "owner_id", "tenant_id"],
            ["rent_invoices.id", "rent_invoices.owner_id", "rent_invoices.tenant_id"],
            name="fk_payment_allocations_invoice",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_payment_allocations_active_pair",
            "payment_id",
            "invoice_id",
            unique=True,
            postgresql_where=text("status = 'APPLIED'"),
        ),
        Index("ix_payment_allocations_invoice_id", "invoice_id"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    payment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="APPLIED", server_default="APPLIED"
    )
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    payment: Mapped["RentPayment"] = relationship(
        back_populates="allocations",
        foreign_keys=[payment_id, owner_id, tenant_id],
        overlaps="allocations,invoice",
    )
    invoice: Mapped["RentInvoice"] = relationship(
        back_populates="allocations",
        foreign_keys=[invoice_id, owner_id, tenant_id],
        overlaps="allocations,payment",
    )


class PaymentRefund(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Refund issued against an unallocated balance of a RentPayment."""

    __tablename__ = "payment_refunds"
    __table_args__ = (
        CheckConstraint("amount > 0", name="payment_refunds_amount"),
        CheckConstraint(
            "status IN ('PENDING', 'COMPLETED', 'FAILED', 'CANCELLED')",
            name="payment_refunds_status",
        ),
        ForeignKeyConstraint(
            ["payment_id", "owner_id", "tenant_id"],
            ["rent_payments.id", "rent_payments.owner_id", "rent_payments.tenant_id"],
            name="fk_payment_refunds_payment",
            ondelete="RESTRICT",
        ),
        Index("ix_payment_refunds_payment_id", "payment_id"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    payment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="COMPLETED", server_default="COMPLETED"
    )
    refunded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    refunded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    payment: Mapped["RentPayment"] = relationship(
        back_populates="refunds",
        foreign_keys=[payment_id, owner_id, tenant_id],
    )


class Deposit(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Security deposit agreement for a bed allocation; balance comes from DepositTransaction ledger."""

    __tablename__ = "deposits"
    __table_args__ = (
        CheckConstraint("agreed_amount >= 0", name="deposits_agreed_amount"),
        CheckConstraint(
            "status IN ('PENDING', 'HELD', 'PARTIALLY_REFUNDED', 'SETTLED', 'FORFEITED')",
            name="deposits_status",
        ),
        UniqueConstraint("id", "owner_id", "tenant_id", name="uq_deposits_id_owner_tenant"),
        ForeignKeyConstraint(
            ["allocation_id", "owner_id", "property_id", "tenant_id"],
            [
                "bed_allocations.id",
                "bed_allocations.owner_id",
                "bed_allocations.property_id",
                "bed_allocations.tenant_id",
            ],
            name="fk_deposits_allocation",
            ondelete="RESTRICT",
        ),
        Index("ix_deposits_owner_tenant", "owner_id", "tenant_id"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    allocation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, unique=True)
    agreed_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="PENDING", server_default="PENDING"
    )

    transactions: Mapped[list["DepositTransaction"]] = relationship(
        back_populates="deposit",
        foreign_keys="DepositTransaction.deposit_id",
    )


class DepositTransaction(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Immutable security deposit ledger transaction (COLLECTION, DEDUCTION, REFUND, ADJUSTMENT)."""

    __tablename__ = "deposit_transactions"
    __table_args__ = (
        CheckConstraint(
            "txn_type IN ('COLLECTION', 'DEDUCTION', 'REFUND', 'ADJUSTMENT')",
            name="deposit_transactions_type",
        ),
        CheckConstraint(
            "amount <> 0 AND (txn_type = 'ADJUSTMENT' OR amount > 0)",
            name="deposit_transactions_amount",
        ),
        ForeignKeyConstraint(
            ["deposit_id", "owner_id", "tenant_id"],
            ["deposits.id", "deposits.owner_id", "deposits.tenant_id"],
            name="fk_deposit_transactions_deposit",
            ondelete="RESTRICT",
        ),
        Index("ix_deposit_transactions_deposit_id", "deposit_id", "occurred_at"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    deposit_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    txn_type: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    reference_number: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    deposit: Mapped["Deposit"] = relationship(
        back_populates="transactions",
        foreign_keys=[deposit_id, owner_id, tenant_id],
    )


class Expense(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Property-level operating expense belonging to an owner."""

    __tablename__ = "expenses"
    __table_args__ = (
        CheckConstraint(
            "category IN ('ELECTRICITY', 'WATER', 'INTERNET', 'MAINTENANCE', "
            "'SALARY', 'STAFF_SALARY', 'FOOD', 'HOUSEKEEPING', 'TAX', 'OTHER')",
            name="expenses_category",
        ),
        CheckConstraint("amount > 0", name="expenses_amount"),
        ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_expenses_property",
            ondelete="RESTRICT",
        ),
        Index("ix_expenses_owner_property_date", "owner_id", "property_id", "expense_date"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    vendor_name: Mapped[str | None] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    receipt_url: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    is_voided: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    void_reason: Mapped[str | None] = mapped_column(Text)


class RentAdjustment(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Immutable rent invoice adjustment (DISCOUNT or EXTRA_CHARGE)."""

    __tablename__ = "rent_adjustments"
    __table_args__ = (
        CheckConstraint("adjustment_type IN ('DISCOUNT', 'EXTRA_CHARGE')", name="rent_adjustments_type"),
        CheckConstraint("amount > 0", name="rent_adjustments_amount"),
        ForeignKeyConstraint(
            ["invoice_id", "owner_id", "tenant_id"],
            ["rent_invoices.id", "rent_invoices.owner_id", "rent_invoices.tenant_id"],
            name="fk_rent_adjustments_invoice",
            ondelete="RESTRICT",
        ),
        Index("ix_rent_adjustments_invoice_id", "invoice_id"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    adjustment_type: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
