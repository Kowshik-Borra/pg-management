import calendar
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import uuid

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.models.finance import PaymentAllocation, PaymentRefund, RentAdjustment, RentInvoice, RentPayment
from app.models.property import Bed
from app.models.tenant import BedAllocation
from app.repositories.rent_repository import RentRepository
from app.schemas.rent import (
    BulkInvoiceGenerateOut,
    BulkInvoiceGenerateRequest,
    ManualInvoiceCreate,
    PaymentCreate,
    PaymentRefundCreate,
    PaymentRefundOut,
    RentAdjustmentCreate,
    RentAdjustmentOut,
    RentInvoiceOut,
    RentPaymentOut,
)
from app.services.audit_service import AuditService
from app.services.isolation import get_optional_tenant_context, require_owner_context, require_tenant_context
from app.services.notifications_service import NotificationService
from app.utils.pdf_receipt import generate_payment_receipt_pdf


def month_bounds(any_date: date) -> tuple[date, date, int]:
    """Return (first_day_of_month, first_day_of_next_month, total_days_in_month)."""
    month_start = any_date.replace(day=1)
    total_days = calendar.monthrange(month_start.year, month_start.month)[1]
    if month_start.month == 12:
        next_month = date(month_start.year + 1, 1, 1)
    else:
        next_month = date(month_start.year, month_start.month + 1, 1)
    return month_start, next_month, total_days


def calculate_prorated_rent(
    *,
    monthly_rent: Decimal,
    alloc_start: date,
    alloc_end: date | None,
    billing_month: date,
) -> tuple[Decimal, date, date]:
    """
    Prorate monthly rent by actual days occupied in the billing month:
    amount = (monthly_rent * occupied_days / total_days_in_month), rounded half-up to 2 decimals.
    Returns (amount_due, period_start, period_end).
    """
    month_start, month_end_excl, total_days = month_bounds(billing_month)
    eff_start = max(alloc_start, month_start)
    eff_end = min(alloc_end, month_end_excl) if alloc_end is not None else month_end_excl
    occupied_days = (eff_end - eff_start).days
    if occupied_days <= 0:
        raise ValidationAppError(
            "Allocation does not overlap the selected billing month",
            error_code="NO_BILLABLE_DAYS",
        )

    if occupied_days >= total_days:
        amount = monthly_rent.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    else:
        amount = (
            monthly_rent * Decimal(occupied_days) / Decimal(total_days)
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return amount, eff_start, eff_end


class RentService:
    """Business logic for rent invoices, payments, refunds, adjustments, overdue checks, and PDF receipts."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        self.db = db
        self.identity = identity
        self.repo = RentRepository(db)
        self.audit = AuditService(db)
        self.notifications = NotificationService(db, identity)

    def _create_invoice_for_allocation(
        self,
        *,
        owner_id: uuid.UUID,
        alloc: BedAllocation,
        bed: Bed,
        billing_month: date,
        due_date: date,
        notes: str | None = None,
    ) -> RentInvoice:
        month_start, _, _ = month_bounds(billing_month)
        base_rent = bed.monthly_rent if bed.monthly_rent > 0 else alloc.monthly_rent
        amount_due, period_start, period_end = calculate_prorated_rent(
            monthly_rent=base_rent,
            alloc_start=alloc.start_date,
            alloc_end=alloc.end_date,
            billing_month=month_start,
        )
        inv = RentInvoice(
            owner_id=owner_id,
            property_id=alloc.property_id,
            tenant_id=alloc.tenant_id,
            allocation_id=alloc.id,
            invoice_number=f"INV-{month_start.strftime('%Y%m')}-{uuid.uuid4().hex[:8].upper()}",
            billing_month=month_start,
            billing_period_start=period_start,
            billing_period_end=period_end,
            due_date=due_date,
            amount_due=amount_due,
            amount_paid=Decimal("0.00"),
            status="PENDING",
            notes=notes,
        )
        self.db.add(inv)
        self.db.flush()
        self.db.refresh(inv)
        return inv

    def create_manual_invoice(
        self,
        payload: ManualInvoiceCreate,
        *,
        ip_address: str | None = None,
    ) -> RentInvoiceOut:
        ctx = require_owner_context(self.identity)
        alloc = self.repo.allocations.get_for_owner_or_404(
            payload.allocation_id,
            ctx.owner_id,
            resource_name="Allocation",
        )
        if alloc.status not in ("ACTIVE", "CLOSED", "CHECKED_OUT"):
            raise ConflictError(
                "Invoices can only be generated for ACTIVE or CLOSED allocations",
                error_code="ALLOCATION_NOT_BILLABLE",
            )

        bed = self.db.get(Bed, alloc.bed_id)
        if bed is None:
            raise NotFoundError("Bed not found")

        month_start, _, _ = month_bounds(payload.billing_month)
        if self.repo.get_active_invoice_for_month(alloc.id, month_start) is not None:
            raise ConflictError(
                f"Invoice already exists for allocation in {month_start.strftime('%Y-%m')}",
                error_code="DUPLICATE_INVOICE",
            )

        due_date = payload.due_date or month_start.replace(day=5)
        try:
            inv = self._create_invoice_for_allocation(
                owner_id=ctx.owner_id,
                alloc=alloc,
                bed=bed,
                billing_month=month_start,
                due_date=due_date,
                notes=payload.notes,
            )
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Duplicate invoice for billing period", error_code="DUPLICATE_INVOICE") from exc

        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="INVOICE_CREATED",
            entity_type="rent_invoices",
            entity_id=inv.id,
            new_values={"invoice_number": inv.invoice_number, "amount_due": str(inv.amount_due)},
            ip_address=ip_address,
        )
        self.notifications.notify_tenant(
            tenant_id=inv.tenant_id,
            owner_id=ctx.owner_id,
            notification_type="RENT_INVOICE_GENERATED",
            title=f"Rent invoice {inv.invoice_number}",
            message=f"Rent invoice for {inv.billing_month.strftime('%B %Y')} (INR {inv.amount_due}) is due on {inv.due_date}.",
            payload={"invoice_id": str(inv.id), "invoice_number": inv.invoice_number},
            event_key=f"invoice:{inv.id}:generated",
        )
        self.db.commit()
        return RentInvoiceOut.model_validate(inv)

    def generate_monthly_invoices(
        self,
        payload: BulkInvoiceGenerateRequest,
        *,
        ip_address: str | None = None,
    ) -> BulkInvoiceGenerateOut:
        ctx = require_owner_context(self.identity)
        month_start, month_end_excl, _ = month_bounds(payload.billing_month)
        due_date = month_start.replace(day=payload.due_day)

        pairs = self.repo.find_billable_allocations_for_month(
            ctx.owner_id,
            month_start=month_start,
            month_end_excl=month_end_excl,
            property_id=payload.property_id,
        )

        generated: list[RentInvoice] = []
        skipped = 0
        for alloc, bed in pairs:
            if self.repo.get_active_invoice_for_month(alloc.id, month_start) is not None:
                skipped += 1
                continue
            inv = self._create_invoice_for_allocation(
                owner_id=ctx.owner_id,
                alloc=alloc,
                bed=bed,
                billing_month=month_start,
                due_date=due_date,
            )
            generated.append(inv)
            self.notifications.notify_tenant(
                tenant_id=inv.tenant_id,
                owner_id=ctx.owner_id,
                notification_type="RENT_INVOICE_GENERATED",
                title=f"Rent invoice {inv.invoice_number}",
                message=f"Rent invoice for {inv.billing_month.strftime('%B %Y')} (INR {inv.amount_due}) is due on {inv.due_date}.",
                payload={"invoice_id": str(inv.id), "invoice_number": inv.invoice_number},
                event_key=f"invoice:{inv.id}:generated",
            )

        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="INVOICES_BULK_GENERATED",
            entity_type="rent_invoices",
            entity_id=None,
            new_values={
                "billing_month": str(month_start),
                "generated": len(generated),
                "skipped": skipped,
            },
            ip_address=ip_address,
        )
        self.db.commit()
        return BulkInvoiceGenerateOut(
            billing_month=month_start,
            generated_count=len(generated),
            skipped_count=skipped,
            invoices=[RentInvoiceOut.model_validate(i) for i in generated],
        )

    def mark_overdue_invoices(self, *, as_of_date: date | None = None) -> int:
        ctx = require_owner_context(self.identity)
        cutoff = as_of_date or date.today()
        res = self.db.execute(
            update(RentInvoice)
            .where(
                RentInvoice.owner_id == ctx.owner_id,
                RentInvoice.status.in_(("PENDING", "PARTIAL")),
                RentInvoice.due_date < cutoff,
                RentInvoice.balance_due > 0,
            )
            .values(status="OVERDUE")
        )
        self.db.commit()
        return int(res.rowcount or 0)

    def list_invoices(
        self,
        *,
        offset: int,
        limit: int,
        property_id: uuid.UUID | None = None,
        tenant_id: uuid.UUID | None = None,
        status: str | None = None,
    ) -> tuple[list[RentInvoiceOut], int]:
        ctx = require_owner_context(self.identity)
        items, total = self.repo.list_invoices(
            ctx.owner_id,
            offset=offset,
            limit=limit,
            property_id=property_id,
            tenant_id=tenant_id,
            status=status,
        )
        return [RentInvoiceOut.model_validate(i) for i in items], total

    def get_invoice(self, invoice_id: uuid.UUID) -> RentInvoiceOut:
        ctx = require_owner_context(self.identity)
        inv = self.repo.get_for_owner_or_404(invoice_id, ctx.owner_id, resource_name="Invoice")
        return RentInvoiceOut.model_validate(inv)

    def record_payment(
        self,
        payload: PaymentCreate,
        *,
        ip_address: str | None = None,
    ) -> RentPaymentOut:
        ctx = require_owner_context(self.identity)
        # Lock invoice FOR UPDATE to serialize concurrent payments on the same invoice.
        inv = self.repo.get_invoice_for_update_or_404(payload.invoice_id, ctx.owner_id)
        if inv.status in ("VOID", "CANCELLED"):
            raise ConflictError("Cannot record payment against a cancelled invoice", error_code="INVOICE_CANCELLED")
        if payload.amount > inv.balance_due:
            raise ValidationAppError(
                f"Payment amount ({payload.amount}) exceeds outstanding invoice balance ({inv.balance_due})",
                error_code="OVERPAYMENT_NOT_ALLOWED",
            )

        receipt_no = self.repo.next_receipt_number(ctx.owner_id)
        ref = (payload.payment_reference or "").strip() or f"PAY-{uuid.uuid4().hex[:10].upper()}"
        payment = RentPayment(
            owner_id=ctx.owner_id,
            property_id=inv.property_id,
            tenant_id=inv.tenant_id,
            payment_reference=ref,
            receipt_number=receipt_no,
            amount=payload.amount,
            payment_method=payload.payment_method,
            status="COMPLETED",
            paid_at=payload.paid_at or datetime.now(timezone.utc),
            recorded_by=ctx.user_id,
        )
        self.db.add(payment)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Duplicate payment reference", error_code="DUPLICATE_PAYMENT_REFERENCE") from exc

        alloc = PaymentAllocation(
            owner_id=ctx.owner_id,
            tenant_id=inv.tenant_id,
            payment_id=payment.id,
            invoice_id=inv.id,
            amount=payload.amount,
            status="APPLIED",
        )
        self.db.add(alloc)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise ValidationAppError(
                "Payment exceeds outstanding invoice balance",
                error_code="OVERPAYMENT_NOT_ALLOWED",
            ) from exc

        self.db.refresh(payment)
        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="RENT_PAYMENT_RECORDED",
            entity_type="rent_payments",
            entity_id=payment.id,
            new_values={
                "receipt_number": payment.receipt_number,
                "amount": str(payment.amount),
                "invoice_id": str(inv.id),
            },
            ip_address=ip_address,
        )
        self.notifications.notify_tenant(
            tenant_id=inv.tenant_id,
            owner_id=ctx.owner_id,
            notification_type="PAYMENT_RECORDED",
            title=f"Payment receipt {payment.receipt_number}",
            message=f"Payment of INR {payment.amount} recorded for invoice {inv.invoice_number}.",
            payload={"payment_id": str(payment.id), "receipt_number": payment.receipt_number},
            event_key=f"payment:{payment.id}:recorded",
        )
        self.db.commit()
        return RentPaymentOut.model_validate(payment)

    def refund_payment(
        self,
        payment_id: uuid.UUID,
        payload: PaymentRefundCreate,
        *,
        ip_address: str | None = None,
    ) -> PaymentRefundOut:
        ctx = require_owner_context(self.identity)
        payment = self.repo.get_payment_for_update_or_404(payment_id, ctx.owner_id)
        if payment.status not in ("COMPLETED", "PARTIALLY_REFUNDED"):
            raise ConflictError(
                f"Cannot refund payment in status {payment.status}",
                error_code="PAYMENT_NOT_REFUNDABLE",
            )

        max_refundable = payment.amount - payment.refunded_amount
        if payload.amount > max_refundable:
            raise ValidationAppError(
                f"Refund ({payload.amount}) exceeds remaining refundable amount ({max_refundable})",
                error_code="REFUND_EXCEEDS_PAYMENT",
            )

        # If refund dips into allocated funds, reverse/adjust allocations atomically so invoices reconcile!
        unallocated = payment.amount - payment.refunded_amount - payment.allocated_amount
        affected_invoice_ids: list[uuid.UUID] = []
        if payload.amount > unallocated:
            to_release = payload.amount - unallocated
            applied_allocs = self.repo.list_applied_allocations_for_payment(payment.id)
            for alloc in applied_allocs:
                if to_release <= 0:
                    break
                orig_amount = alloc.amount
                affected_invoice_ids.append(alloc.invoice_id)
                alloc.status = "REVERSED"
                self.db.flush()

                if orig_amount > to_release:
                    remainder = orig_amount - to_release
                    self.db.add(
                        PaymentAllocation(
                            owner_id=ctx.owner_id,
                            tenant_id=alloc.tenant_id,
                            payment_id=payment.id,
                            invoice_id=alloc.invoice_id,
                            amount=remainder,
                            status="APPLIED",
                        )
                    )
                    self.db.flush()
                    to_release = Decimal("0.00")
                else:
                    to_release -= orig_amount

        for inv_id in affected_invoice_ids:
            inv_row = self.repo.get_invoice_for_update_or_404(inv_id, ctx.owner_id)
            if inv_row.status == "PARTIALLY_PAID":
                inv_row.status = "PARTIAL"
            elif inv_row.status == "ISSUED":
                inv_row.status = "PENDING"

        refund = PaymentRefund(
            owner_id=ctx.owner_id,
            tenant_id=payment.tenant_id,
            payment_id=payment.id,
            amount=payload.amount,
            reason=payload.reason.strip(),
            status="COMPLETED",
            refunded_by=ctx.user_id,
        )
        self.db.add(refund)
        self.db.flush()
        self.db.refresh(refund)
        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="RENT_PAYMENT_REFUNDED",
            entity_type="payment_refunds",
            entity_id=refund.id,
            new_values={"payment_id": str(payment.id), "amount": str(refund.amount), "reason": refund.reason},
            ip_address=ip_address,
        )
        self.db.commit()
        return PaymentRefundOut.model_validate(refund)

    def adjust_invoice(
        self,
        invoice_id: uuid.UUID,
        payload: RentAdjustmentCreate,
        *,
        ip_address: str | None = None,
    ) -> RentInvoiceOut:
        ctx = require_owner_context(self.identity)
        inv = self.repo.get_invoice_for_update_or_404(invoice_id, ctx.owner_id)
        if inv.status in ("VOID", "CANCELLED"):
            raise ConflictError("Cannot adjust a cancelled invoice", error_code="INVOICE_CANCELLED")

        if payload.adjustment_type == "DISCOUNT":
            new_due = inv.amount_due - payload.amount
            if new_due <= Decimal("0.00") or new_due < inv.amount_paid:
                raise ValidationAppError(
                    "Discount cannot reduce amount_due below amount_paid or zero",
                    error_code="INVALID_ADJUSTMENT",
                )
        else:
            new_due = inv.amount_due + payload.amount

        adj = RentAdjustment(
            owner_id=ctx.owner_id,
            tenant_id=inv.tenant_id,
            invoice_id=inv.id,
            adjustment_type=payload.adjustment_type,
            amount=payload.amount,
            reason=payload.reason.strip(),
            recorded_by=ctx.user_id,
        )
        self.db.add(adj)
        inv.amount_due = new_due
        if inv.amount_paid == new_due:
            inv.status = "PAID"
        elif inv.amount_paid > Decimal("0.00"):
            inv.status = "PARTIAL"
        else:
            inv.status = "PENDING"

        self.db.flush()
        self.db.refresh(inv)
        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="INVOICE_ADJUSTED",
            entity_type="rent_invoices",
            entity_id=inv.id,
            new_values={
                "adjustment_type": payload.adjustment_type,
                "amount": str(payload.amount),
                "new_amount_due": str(new_due),
                "reason": adj.reason,
            },
            ip_address=ip_address,
        )
        self.db.commit()
        return RentInvoiceOut.model_validate(inv)

    def list_payments(
        self,
        *,
        offset: int,
        limit: int,
        property_id: uuid.UUID | None = None,
        tenant_id: uuid.UUID | None = None,
        payment_method: str | None = None,
    ) -> tuple[list[RentPaymentOut], int]:
        ctx = require_owner_context(self.identity)
        items, total = self.repo.list_payments(
            ctx.owner_id,
            offset=offset,
            limit=limit,
            property_id=property_id,
            tenant_id=tenant_id,
            payment_method=payment_method,
        )
        return [RentPaymentOut.model_validate(p) for p in items], total

    def list_overdue(self, *, offset: int, limit: int, as_of_date: date | None = None) -> tuple[list[RentInvoiceOut], int]:
        ctx = require_owner_context(self.identity)
        items, total = self.repo.list_overdue_invoices(
            ctx.owner_id,
            as_of_date=as_of_date or date.today(),
            offset=offset,
            limit=limit,
        )
        return [RentInvoiceOut.model_validate(i) for i in items], total

    def list_tenant_receipts_for_owner(self, tenant_id: uuid.UUID) -> list[RentPaymentOut]:
        ctx = require_owner_context(self.identity)
        self.repo.tenants.get_for_owner_or_404(tenant_id, ctx.owner_id, resource_name="Tenant")
        items, _ = self.repo.list_payments(ctx.owner_id, offset=0, limit=100, tenant_id=tenant_id)
        return [RentPaymentOut.model_validate(p) for p in items]

    def get_receipt_pdf(self, payment_id: uuid.UUID) -> tuple[str, bytes]:
        if self.identity.role == "PG_OWNER":
            ctx = require_owner_context(self.identity)
            res = self.repo.get_receipt_context(payment_id=payment_id, owner_id=ctx.owner_id)
        elif self.identity.role == "TENANT":
            t_ctx = require_tenant_context(self.identity)
            res = self.repo.get_receipt_context(payment_id=payment_id, tenant_id=t_ctx.tenant_ids)
        else:
            res = None

        if res is None:
            raise NotFoundError("Payment receipt not found")

        payment, prop, tenant, business_name, allocs = res
        receipt_no = payment.receipt_number or payment.payment_reference
        pdf_bytes = generate_payment_receipt_pdf(
            receipt_number=receipt_no,
            payment_reference=payment.payment_reference,
            paid_at=payment.paid_at,
            amount=payment.amount,
            payment_method=payment.payment_method,
            status=payment.status,
            owner_business_name=business_name,
            property_name=prop.name,
            tenant_name=tenant.full_name,
            tenant_phone=tenant.phone,
            allocations=[(inv_no, Decimal(str(amt))) for inv_no, amt in allocs],
        )
        return f"{receipt_no}.pdf", pdf_bytes

    def list_my_invoices_as_tenant(self) -> list[RentInvoiceOut]:
        ctx = get_optional_tenant_context(self.identity)
        if ctx is None:
            return []
        return [RentInvoiceOut.model_validate(i) for i in self.repo.list_invoices_for_tenant(ctx.tenant_ids)]

    def list_my_payments_as_tenant(self) -> list[RentPaymentOut]:
        ctx = get_optional_tenant_context(self.identity)
        if ctx is None:
            return []
        return [RentPaymentOut.model_validate(p) for p in self.repo.list_payments_for_tenant(ctx.tenant_ids)]
