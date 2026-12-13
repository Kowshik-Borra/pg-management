from datetime import date, datetime, timezone
from pathlib import Path
import uuid

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.exceptions import ConflictError, NotFoundError
from app.models.finance import Expense
from app.repositories.expenses_repository import ExpenseRepository
from app.schemas.expenses import ExpenseCreate, ExpenseOut, ExpenseUpdate
from app.services.audit_service import AuditService
from app.services.isolation import require_owner_context
from app.utils.file_upload import RECEIPT_MIME_TO_EXT, resolve_upload_file, save_private_upload


class ExpenseService:
    """Business logic for property-scoped expenses, receipt uploads, updates, and soft-void."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        self.db = db
        self.identity = identity
        self.repo = ExpenseRepository(db)
        self.audit = AuditService(db)

    def create_expense(
        self,
        payload: ExpenseCreate,
        *,
        ip_address: str | None = None,
    ) -> ExpenseOut:
        ctx = require_owner_context(self.identity)
        prop = self.repo.properties.get_for_owner_or_404(payload.property_id, ctx.owner_id, resource_name="Property")

        exp = Expense(
            owner_id=ctx.owner_id,
            property_id=prop.id,
            category=payload.category,
            amount=payload.amount,
            expense_date=payload.expense_date,
            vendor_name=payload.vendor_name,
            description=payload.description,
            recorded_by=ctx.user_id,
        )
        self.db.add(exp)
        self.db.flush()
        self.db.refresh(exp)
        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="EXPENSE_CREATED",
            entity_type="expenses",
            entity_id=exp.id,
            new_values={"property_id": str(prop.id), "category": exp.category, "amount": str(exp.amount)},
            ip_address=ip_address,
        )
        self.db.commit()
        return ExpenseOut.model_validate(exp)

    def upload_receipt(self, expense_id: uuid.UUID, file: UploadFile) -> ExpenseOut:
        ctx = require_owner_context(self.identity)
        exp = self.repo.get_for_owner_or_404(expense_id, ctx.owner_id, resource_name="Expense")
        if exp.is_voided:
            raise ConflictError("Cannot attach receipt to a voided expense", error_code="EXPENSE_VOIDED")

        receipt_ref = save_private_upload(
            file,
            subdir=f"expenses/{exp.property_id}",
            allowed_mimes=RECEIPT_MIME_TO_EXT,
        )
        exp.receipt_url = receipt_ref
        self.db.flush()
        self.db.refresh(exp)
        self.db.commit()
        return ExpenseOut.model_validate(exp)

    def get_receipt_file(self, expense_id: uuid.UUID) -> tuple[Path, str]:
        ctx = require_owner_context(self.identity)
        exp = self.repo.get_for_owner_or_404(expense_id, ctx.owner_id, resource_name="Expense")
        if not exp.receipt_url:
            raise NotFoundError("Expense receipt not found", error_code="RECEIPT_NOT_FOUND")
        resolved = resolve_upload_file(exp.receipt_url)
        if resolved is None:
            raise NotFoundError("Expense receipt file missing", error_code="RECEIPT_NOT_FOUND")
        return resolved

    def list_expenses(
        self,
        *,
        offset: int,
        limit: int,
        property_id: uuid.UUID | None = None,
        category: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        include_voided: bool = False,
    ) -> tuple[list[ExpenseOut], int]:
        ctx = require_owner_context(self.identity)
        items, total = self.repo.list_expenses(
            ctx.owner_id,
            offset=offset,
            limit=limit,
            property_id=property_id,
            category=category,
            start_date=start_date,
            end_date=end_date,
            include_voided=include_voided,
        )
        return [ExpenseOut.model_validate(e) for e in items], total

    def update_expense(self, expense_id: uuid.UUID, payload: ExpenseUpdate) -> ExpenseOut:
        ctx = require_owner_context(self.identity)
        exp = self.repo.get_for_owner_or_404(expense_id, ctx.owner_id, resource_name="Expense")
        if exp.is_voided:
            raise ConflictError("Cannot update a voided expense", error_code="EXPENSE_VOIDED")

        for field, val in payload.model_dump(exclude_unset=True).items():
            setattr(exp, field, val)

        self.db.flush()
        self.db.refresh(exp)
        self.db.commit()
        return ExpenseOut.model_validate(exp)

    def void_expense(
        self,
        expense_id: uuid.UUID,
        *,
        reason: str,
        ip_address: str | None = None,
    ) -> ExpenseOut:
        ctx = require_owner_context(self.identity)
        exp = self.repo.get_for_owner_or_404(expense_id, ctx.owner_id, resource_name="Expense")
        if exp.is_voided:
            raise ConflictError("Expense is already voided", error_code="EXPENSE_ALREADY_VOIDED")

        exp.is_voided = True
        exp.voided_at = datetime.now(timezone.utc)
        exp.voided_by = ctx.user_id
        exp.void_reason = reason.strip()

        self.db.flush()
        self.db.refresh(exp)
        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="EXPENSE_VOIDED",
            entity_type="expenses",
            entity_id=exp.id,
            new_values={"reason": exp.void_reason, "amount": str(exp.amount)},
            ip_address=ip_address,
        )
        self.db.commit()
        return ExpenseOut.model_validate(exp)
