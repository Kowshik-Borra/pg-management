from datetime import date
from decimal import Decimal
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.finance import Expense, RentInvoice, RentPayment
from app.models.property import PGProperty
from app.repositories.base import OwnerScopedRepository


class ReportsRepository:
    """Owner-scoped aggregation queries for revenue, expenses, and property profitability."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.properties = OwnerScopedRepository(db, PGProperty)

    def get_revenue_by_month(
        self,
        owner_id: uuid.UUID,
        *,
        property_id: uuid.UUID | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, object]]:
        month_expr = func.to_char(RentInvoice.billing_month, "YYYY-MM")
        stmt = (
            select(
                month_expr.label("month"),
                func.coalesce(func.sum(RentInvoice.amount_due), Decimal("0.00")).label("billed"),
                func.coalesce(func.sum(RentInvoice.amount_paid), Decimal("0.00")).label("collected"),
                func.coalesce(func.sum(RentInvoice.balance_due), Decimal("0.00")).label("outstanding"),
            )
            .where(
                RentInvoice.owner_id == owner_id,
                RentInvoice.status.notin_(("VOID", "CANCELLED")),
            )
            .group_by(month_expr)
            .order_by(month_expr.asc())
        )
        if property_id is not None:
            stmt = stmt.where(RentInvoice.property_id == property_id)
        if start_date is not None:
            stmt = stmt.where(RentInvoice.billing_month >= start_date.replace(day=1))
        if end_date is not None:
            stmt = stmt.where(RentInvoice.billing_month <= end_date)

        rows = self.db.execute(stmt).all()
        return [
            {
                "month": r.month,
                "billed": Decimal(str(r.billed)),
                "collected": Decimal(str(r.collected)),
                "outstanding": Decimal(str(r.outstanding)),
            }
            for r in rows
        ]

    def get_expenses_by_month_and_category(
        self,
        owner_id: uuid.UUID,
        *,
        property_id: uuid.UUID | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, object]]:
        month_expr = func.to_char(Expense.expense_date, "YYYY-MM")
        stmt = (
            select(
                month_expr.label("month"),
                Expense.category.label("category"),
                func.coalesce(func.sum(Expense.amount), Decimal("0.00")).label("total"),
            )
            .where(Expense.owner_id == owner_id, Expense.is_voided.is_(False))
            .group_by(month_expr, Expense.category)
            .order_by(month_expr.asc(), Expense.category.asc())
        )
        if property_id is not None:
            stmt = stmt.where(Expense.property_id == property_id)
        if start_date is not None:
            stmt = stmt.where(Expense.expense_date >= start_date)
        if end_date is not None:
            stmt = stmt.where(Expense.expense_date <= end_date)

        rows = self.db.execute(stmt).all()
        return [
            {
                "month": r.month,
                "category": r.category,
                "total": Decimal(str(r.total)),
            }
            for r in rows
        ]

    def get_property_profitability(
        self,
        owner_id: uuid.UUID,
        *,
        property_id: uuid.UUID | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, object]]:
        prop_stmt = select(PGProperty).where(PGProperty.owner_id == owner_id).order_by(PGProperty.name.asc())
        if property_id is not None:
            prop_stmt = prop_stmt.where(PGProperty.id == property_id)
        props = list(self.db.scalars(prop_stmt).all())
        if not props:
            return []

        rev_stmt = (
            select(
                RentPayment.property_id,
                func.coalesce(func.sum(RentPayment.amount - RentPayment.refunded_amount), Decimal("0.00")).label("collected"),
            )
            .where(
                RentPayment.owner_id == owner_id,
                RentPayment.status.in_(("COMPLETED", "PARTIALLY_REFUNDED")),
            )
            .group_by(RentPayment.property_id)
        )
        if property_id is not None:
            rev_stmt = rev_stmt.where(RentPayment.property_id == property_id)
        if start_date is not None:
            rev_stmt = rev_stmt.where(func.date(RentPayment.paid_at) >= start_date)
        if end_date is not None:
            rev_stmt = rev_stmt.where(func.date(RentPayment.paid_at) <= end_date)
        rev_map = {r.property_id: Decimal(str(r.collected)) for r in self.db.execute(rev_stmt).all()}

        exp_stmt = (
            select(
                Expense.property_id,
                func.coalesce(func.sum(Expense.amount), Decimal("0.00")).label("total_exp"),
            )
            .where(Expense.owner_id == owner_id, Expense.is_voided.is_(False))
            .group_by(Expense.property_id)
        )
        if property_id is not None:
            exp_stmt = exp_stmt.where(Expense.property_id == property_id)
        if start_date is not None:
            exp_stmt = exp_stmt.where(Expense.expense_date >= start_date)
        if end_date is not None:
            exp_stmt = exp_stmt.where(Expense.expense_date <= end_date)
        exp_map = {r.property_id: Decimal(str(r.total_exp)) for r in self.db.execute(exp_stmt).all()}

        result: list[dict[str, object]] = []
        for p in props:
            collected = rev_map.get(p.id, Decimal("0.00"))
            total_exp = exp_map.get(p.id, Decimal("0.00"))
            result.append(
                {
                    "property_id": p.id,
                    "property_name": p.name,
                    "collected_revenue": collected,
                    "total_expenses": total_exp,
                    "net_operating_income": collected - total_exp,
                }
            )
        return result
