from datetime import date
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.finance import Expense
from app.models.property import PGProperty
from app.repositories.base import OwnerScopedRepository


class ExpenseRepository(OwnerScopedRepository[Expense]):
    """Data-access layer for property-scoped expenses."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Expense)
        self.properties = OwnerScopedRepository(db, PGProperty)

    def list_expenses(
        self,
        owner_id: uuid.UUID,
        *,
        offset: int,
        limit: int,
        property_id: uuid.UUID | None = None,
        category: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        include_voided: bool = False,
    ) -> tuple[list[Expense], int]:
        stmt = self.scoped_select(owner_id)
        if not include_voided:
            stmt = stmt.where(Expense.is_voided.is_(False))
        if property_id is not None:
            stmt = stmt.where(Expense.property_id == property_id)
        if category is not None:
            stmt = stmt.where(Expense.category == category)
        if start_date is not None:
            stmt = stmt.where(Expense.expense_date >= start_date)
        if end_date is not None:
            stmt = stmt.where(Expense.expense_date <= end_date)

        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(Expense.expense_date.desc(), Expense.created_at.desc())
                .offset(offset)
                .limit(limit)
            ).all()
        )
        return items, total
