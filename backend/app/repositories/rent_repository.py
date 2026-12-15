from collections.abc import Sequence
from datetime import date
import uuid

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.finance import PaymentAllocation, PaymentRefund, RentAdjustment, RentInvoice, RentPayment
from app.models.property import Bed, PGProperty
from app.models.tenant import BedAllocation, Tenant
from app.repositories.base import OwnerScopedRepository


class RentRepository(OwnerScopedRepository[RentInvoice]):
    """Data-access layer for rent invoices, payments, allocations, refunds, and adjustments."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, RentInvoice)
        self.payments = OwnerScopedRepository(db, RentPayment)
        self.allocations = OwnerScopedRepository(db, BedAllocation)
        self.tenants = OwnerScopedRepository(db, Tenant)

    def next_receipt_number(self, owner_id: uuid.UUID) -> str:
        res = self.db.execute(
            text("SELECT fn_next_receipt_number(CAST(:owner_id AS uuid))"),
            {"owner_id": str(owner_id)},
        ).scalar_one()
        return str(res)

    def get_invoice_for_update_or_404(self, invoice_id: uuid.UUID, owner_id: uuid.UUID) -> RentInvoice:
        inv = self.db.scalar(
            select(RentInvoice)
            .where(RentInvoice.id == invoice_id, RentInvoice.owner_id == owner_id)
            .with_for_update()
        )
        if inv is None:
            raise NotFoundError("Invoice not found")
        return inv

    def get_payment_for_update_or_404(self, payment_id: uuid.UUID, owner_id: uuid.UUID) -> RentPayment:
        pmt = self.db.scalar(
            select(RentPayment)
            .where(RentPayment.id == payment_id, RentPayment.owner_id == owner_id)
            .with_for_update()
        )
        if pmt is None:
            raise NotFoundError("Payment not found")
        return pmt

    def get_active_invoice_for_month(self, allocation_id: uuid.UUID, billing_month: date) -> RentInvoice | None:
        return self.db.scalar(
            select(RentInvoice).where(
                RentInvoice.allocation_id == allocation_id,
                RentInvoice.billing_month == billing_month,
                RentInvoice.status.notin_(("VOID", "CANCELLED")),
            )
        )

    def find_billable_allocations_for_month(
        self,
        owner_id: uuid.UUID,
        *,
        month_start: date,
        month_end_excl: date,
        property_id: uuid.UUID | None = None,
    ) -> list[tuple[BedAllocation, Bed]]:
        stmt = (
            select(BedAllocation, Bed)
            .join(Bed, BedAllocation.bed_id == Bed.id)
            .where(
                BedAllocation.owner_id == owner_id,
                BedAllocation.status.in_(("ACTIVE", "CLOSED", "CHECKED_OUT")),
                BedAllocation.start_date < month_end_excl,
                (BedAllocation.end_date.is_(None)) | (BedAllocation.end_date > month_start),
            )
        )
        if property_id is not None:
            stmt = stmt.where(BedAllocation.property_id == property_id)
        rows = list(self.db.execute(stmt.order_by(BedAllocation.created_at.asc())).all())
        return [(r[0], r[1]) for r in rows]

    def list_invoices(
        self,
        owner_id: uuid.UUID,
        *,
        offset: int,
        limit: int,
        property_id: uuid.UUID | None = None,
        tenant_id: uuid.UUID | None = None,
        status: str | None = None,
    ) -> tuple[list[RentInvoice], int]:
        stmt = self.scoped_select(owner_id)
        if property_id is not None:
            stmt = stmt.where(RentInvoice.property_id == property_id)
        if tenant_id is not None:
            stmt = stmt.where(RentInvoice.tenant_id == tenant_id)
        if status is not None:
            stmt = stmt.where(RentInvoice.status == status)
        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(RentInvoice.billing_month.desc(), RentInvoice.created_at.desc())
                .offset(offset)
                .limit(limit)
            ).all()
        )
        return items, total

    def list_overdue_invoices(
        self,
        owner_id: uuid.UUID,
        *,
        as_of_date: date,
        offset: int,
        limit: int,
    ) -> tuple[list[RentInvoice], int]:
        stmt = self.scoped_select(owner_id).where(
            RentInvoice.status.in_(("PENDING", "PARTIAL", "OVERDUE")),
            RentInvoice.due_date < as_of_date,
            RentInvoice.balance_due > 0,
        )
        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(RentInvoice.due_date.asc()).offset(offset).limit(limit)
            ).all()
        )
        return items, total

    def list_payments(
        self,
        owner_id: uuid.UUID,
        *,
        offset: int,
        limit: int,
        property_id: uuid.UUID | None = None,
        tenant_id: uuid.UUID | None = None,
        payment_method: str | None = None,
    ) -> tuple[list[RentPayment], int]:
        stmt = self.payments.scoped_select(owner_id)
        if property_id is not None:
            stmt = stmt.where(RentPayment.property_id == property_id)
        if tenant_id is not None:
            stmt = stmt.where(RentPayment.tenant_id == tenant_id)
        if payment_method is not None:
            stmt = stmt.where(RentPayment.payment_method == payment_method)
        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(RentPayment.paid_at.desc()).offset(offset).limit(limit)
            ).all()
        )
        return items, total

    def list_applied_allocations_for_payment(self, payment_id: uuid.UUID) -> list[PaymentAllocation]:
        return list(
            self.db.scalars(
                select(PaymentAllocation)
                .where(
                    PaymentAllocation.payment_id == payment_id,
                    PaymentAllocation.status == "APPLIED",
                )
                .order_by(PaymentAllocation.created_at.desc())
                .with_for_update()
            ).all()
        )

    def get_receipt_context(
        self,
        *,
        payment_id: uuid.UUID,
        owner_id: uuid.UUID | None = None,
        tenant_id: uuid.UUID | Sequence[uuid.UUID] | None = None,
    ) -> tuple[RentPayment, PGProperty, Tenant, str, list[tuple[str, object]]] | None:
        stmt = (
            select(RentPayment, PGProperty, Tenant)
            .join(PGProperty, RentPayment.property_id == PGProperty.id)
            .join(Tenant, RentPayment.tenant_id == Tenant.id)
            .where(RentPayment.id == payment_id)
        )
        if owner_id is not None:
            stmt = stmt.where(RentPayment.owner_id == owner_id)
        if tenant_id is not None:
            tids = [tenant_id] if isinstance(tenant_id, uuid.UUID) else list(tenant_id)
            if not tids:
                return None
            stmt = stmt.where(RentPayment.tenant_id.in_(tids))

        row = self.db.execute(stmt).first()
        if row is None:
            return None
        payment, prop, tenant = row[0], row[1], row[2]

        business_name = (
            self.db.execute(
                text("SELECT business_name FROM owner_profiles WHERE id = :oid"),
                {"oid": str(payment.owner_id)},
            ).scalar_one_or_none()
            or prop.name
        )

        alloc_rows = list(
            self.db.execute(
                select(RentInvoice.invoice_number, PaymentAllocation.amount)
                .join(RentInvoice, PaymentAllocation.invoice_id == RentInvoice.id)
                .where(
                    PaymentAllocation.payment_id == payment.id,
                    PaymentAllocation.status == "APPLIED",
                )
            ).all()
        )
        return payment, prop, tenant, str(business_name), [(r[0], r[1]) for r in alloc_rows]

    def list_invoices_for_tenant(self, tenant_id: uuid.UUID | Sequence[uuid.UUID]) -> list[RentInvoice]:
        tids = [tenant_id] if isinstance(tenant_id, uuid.UUID) else list(tenant_id)
        if not tids:
            return []
        return list(
            self.db.scalars(
                select(RentInvoice)
                .where(RentInvoice.tenant_id.in_(tids))
                .order_by(RentInvoice.billing_month.desc())
            ).all()
        )

    def list_payments_for_tenant(self, tenant_id: uuid.UUID | Sequence[uuid.UUID]) -> list[RentPayment]:
        tids = [tenant_id] if isinstance(tenant_id, uuid.UUID) else list(tenant_id)
        if not tids:
            return []
        return list(
            self.db.scalars(
                select(RentPayment)
                .where(RentPayment.tenant_id.in_(tids))
                .order_by(RentPayment.paid_at.desc())
            ).all()
        )
