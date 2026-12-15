from decimal import Decimal
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.exceptions import ConflictError, ValidationAppError
from app.models.finance import Deposit, DepositTransaction
from app.models.tenant import BedAllocation
from app.repositories.deposits_repository import DepositRepository
from app.schemas.deposits import (
    DepositCreate,
    DepositDeductionCreate,
    DepositOut,
    DepositRefundCreate,
    DepositTransactionOut,
)
from app.services.audit_service import AuditService
from app.services.isolation import get_optional_tenant_context, require_owner_context


class DepositService:
    """Business logic for security deposit agreements and immutable ledger transactions."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        self.db = db
        self.identity = identity
        self.repo = DepositRepository(db)
        self.audit = AuditService(db)

    def _to_out(self, dep: Deposit) -> DepositOut:
        bal = self.repo.get_balance(dep.id)
        return DepositOut(
            id=dep.id,
            owner_id=dep.owner_id,
            property_id=dep.property_id,
            tenant_id=dep.tenant_id,
            allocation_id=dep.allocation_id,
            agreed_amount=dep.agreed_amount,
            current_balance=bal,
            status=dep.status,
            created_at=dep.created_at,
            updated_at=dep.updated_at,
        )

    def create_deposit(self, payload: DepositCreate, *, ip_address: str | None = None) -> DepositOut:
        ctx = require_owner_context(self.identity)
        alloc = self.repo.allocations.get_for_owner_or_404(
            payload.allocation_id,
            ctx.owner_id,
            resource_name="Allocation",
        )
        if self.repo.get_by_allocation_id(ctx.owner_id, alloc.id) is not None:
            raise ConflictError("Deposit already exists for this allocation", error_code="DEPOSIT_ALREADY_EXISTS")

        dep = Deposit(
            owner_id=ctx.owner_id,
            property_id=alloc.property_id,
            tenant_id=alloc.tenant_id,
            allocation_id=alloc.id,
            agreed_amount=payload.agreed_amount,
            status="PENDING",
        )
        self.db.add(dep)
        self.db.flush()

        if payload.collected_amount > Decimal("0.00"):
            txn = DepositTransaction(
                owner_id=ctx.owner_id,
                deposit_id=dep.id,
                tenant_id=alloc.tenant_id,
                txn_type="COLLECTION",
                amount=payload.collected_amount,
                reference_number=payload.reference_number,
                notes=payload.notes or "Initial deposit collection",
                recorded_by=ctx.user_id,
            )
            self.db.add(txn)
            self.db.flush()

        self.db.refresh(dep)
        out = self._to_out(dep)
        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="DEPOSIT_CREATED",
            entity_type="deposits",
            entity_id=dep.id,
            new_values={"agreed_amount": str(dep.agreed_amount), "collected": str(payload.collected_amount)},
            ip_address=ip_address,
        )
        self.db.commit()
        return out

    def list_deposits(
        self,
        *,
        offset: int,
        limit: int,
        property_id: uuid.UUID | None = None,
        tenant_id: uuid.UUID | None = None,
    ) -> tuple[list[DepositOut], int]:
        ctx = require_owner_context(self.identity)
        items, total = self.repo.list_deposits(
            ctx.owner_id,
            offset=offset,
            limit=limit,
            property_id=property_id,
            tenant_id=tenant_id,
        )
        return [self._to_out(d) for d in items], total

    def record_deduction(
        self,
        deposit_id: uuid.UUID,
        payload: DepositDeductionCreate,
        *,
        ip_address: str | None = None,
    ) -> DepositTransactionOut:
        ctx = require_owner_context(self.identity)
        dep = self.repo.get_deposit_for_update_or_404(deposit_id, ctx.owner_id)
        available = self.repo.get_balance(dep.id)
        if payload.amount > available:
            raise ValidationAppError(
                f"Deduction ({payload.amount}) exceeds available deposit balance ({available})",
                error_code="INSUFFICIENT_DEPOSIT_BALANCE",
            )

        txn = DepositTransaction(
            owner_id=ctx.owner_id,
            deposit_id=dep.id,
            tenant_id=dep.tenant_id,
            txn_type="DEDUCTION",
            amount=payload.amount,
            notes=payload.reason.strip(),
            recorded_by=ctx.user_id,
        )
        self.db.add(txn)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise ValidationAppError(
                "Deduction exceeds available deposit balance",
                error_code="INSUFFICIENT_DEPOSIT_BALANCE",
            ) from exc

        self.db.refresh(txn)
        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="DEPOSIT_DEDUCTION",
            entity_type="deposit_transactions",
            entity_id=txn.id,
            new_values={"deposit_id": str(dep.id), "amount": str(txn.amount), "reason": payload.reason},
            ip_address=ip_address,
        )
        self.db.commit()
        return DepositTransactionOut.model_validate(txn)

    def record_refund(
        self,
        deposit_id: uuid.UUID,
        payload: DepositRefundCreate,
        *,
        ip_address: str | None = None,
    ) -> DepositTransactionOut:
        ctx = require_owner_context(self.identity)
        dep = self.repo.get_deposit_for_update_or_404(deposit_id, ctx.owner_id)
        alloc = self.db.get(BedAllocation, dep.allocation_id)

        if alloc is not None and alloc.status == "ACTIVE" and not payload.override_active_stay:
            raise ConflictError(
                "Cannot refund deposit while allocation is still ACTIVE without explicit owner override and reason",
                error_code="DEPOSIT_REFUND_BLOCKED_ACTIVE_STAY",
            )

        available = self.repo.get_balance(dep.id)
        if payload.amount > available:
            raise ValidationAppError(
                f"Refund ({payload.amount}) exceeds available deposit balance ({available})",
                error_code="INSUFFICIENT_DEPOSIT_BALANCE",
            )

        txn = DepositTransaction(
            owner_id=ctx.owner_id,
            deposit_id=dep.id,
            tenant_id=dep.tenant_id,
            txn_type="REFUND",
            amount=payload.amount,
            reference_number=payload.reference_number,
            notes=payload.reason.strip(),
            recorded_by=ctx.user_id,
        )
        self.db.add(txn)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise ValidationAppError(
                "Refund exceeds available deposit balance",
                error_code="INSUFFICIENT_DEPOSIT_BALANCE",
            ) from exc

        self.db.refresh(txn)
        action = "DEPOSIT_REFUND_OVERRIDE" if (alloc is not None and alloc.status == "ACTIVE") else "DEPOSIT_REFUND"
        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action=action,
            entity_type="deposit_transactions",
            entity_id=txn.id,
            new_values={
                "deposit_id": str(dep.id),
                "amount": str(txn.amount),
                "reason": payload.reason,
                "override_active_stay": payload.override_active_stay,
            },
            ip_address=ip_address,
        )
        self.db.commit()
        return DepositTransactionOut.model_validate(txn)

    def list_transactions(self, deposit_id: uuid.UUID) -> list[DepositTransactionOut]:
        ctx = require_owner_context(self.identity)
        self.repo.get_for_owner_or_404(deposit_id, ctx.owner_id, resource_name="Deposit")
        txns = self.repo.list_transactions(ctx.owner_id, deposit_id)
        return [DepositTransactionOut.model_validate(t) for t in txns]

    def list_my_deposits_as_tenant(self) -> list[DepositOut]:
        ctx = get_optional_tenant_context(self.identity)
        if ctx is None:
            return []
        return [self._to_out(d) for d in self.repo.list_deposits_for_tenant(ctx.tenant_ids)]
