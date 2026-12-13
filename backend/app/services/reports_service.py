from datetime import date
from decimal import Decimal
import uuid

from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.repositories.reports_repository import ReportsRepository
from app.schemas.reports import (
    ExpenseBreakdownItem,
    ExpenseReportOut,
    MonthlyRevenueItem,
    PropertyProfitabilityItem,
    RevenueReportOut,
)
from app.services.isolation import require_owner_context
from app.utils.excel_export import generate_financial_report_xlsx


class ReportsService:
    """Owner-scoped financial reporting and Excel export service."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        self.ctx = require_owner_context(identity)
        self.repo = ReportsRepository(db)

    def _validate_property_scope(self, property_id: uuid.UUID | None) -> None:
        if property_id is not None:
            self.repo.properties.get_for_owner_or_404(property_id, self.ctx.owner_id, resource_name="Property")

    def get_revenue_report(
        self,
        *,
        property_id: uuid.UUID | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> RevenueReportOut:
        self._validate_property_scope(property_id)
        rows = self.repo.get_revenue_by_month(
            self.ctx.owner_id,
            property_id=property_id,
            start_date=start_date,
            end_date=end_date,
        )
        monthly = [MonthlyRevenueItem(**r) for r in rows]
        return RevenueReportOut(
            total_billed=sum((m.billed for m in monthly), Decimal("0.00")),
            total_collected=sum((m.collected for m in monthly), Decimal("0.00")),
            total_outstanding=sum((m.outstanding for m in monthly), Decimal("0.00")),
            monthly=monthly,
        )

    def get_expense_report(
        self,
        *,
        property_id: uuid.UUID | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> ExpenseReportOut:
        self._validate_property_scope(property_id)
        exp_rows = self.repo.get_expenses_by_month_and_category(
            self.ctx.owner_id,
            property_id=property_id,
            start_date=start_date,
            end_date=end_date,
        )
        prof_rows = self.repo.get_property_profitability(
            self.ctx.owner_id,
            property_id=property_id,
            start_date=start_date,
            end_date=end_date,
        )
        breakdown = [ExpenseBreakdownItem(**r) for r in exp_rows]
        profitability = [PropertyProfitabilityItem(**r) for r in prof_rows]
        return ExpenseReportOut(
            total_expenses=sum((b.total for b in breakdown), Decimal("0.00")),
            breakdown=breakdown,
            profitability=profitability,
        )

    def export_excel(
        self,
        *,
        property_id: uuid.UUID | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> bytes:
        self._validate_property_scope(property_id)
        rev_rows = self.repo.get_revenue_by_month(
            self.ctx.owner_id,
            property_id=property_id,
            start_date=start_date,
            end_date=end_date,
        )
        exp_rows = self.repo.get_expenses_by_month_and_category(
            self.ctx.owner_id,
            property_id=property_id,
            start_date=start_date,
            end_date=end_date,
        )
        prof_rows = self.repo.get_property_profitability(
            self.ctx.owner_id,
            property_id=property_id,
            start_date=start_date,
            end_date=end_date,
        )
        return generate_financial_report_xlsx(
            revenue_rows=rev_rows,
            expense_rows=exp_rows,
            profitability_rows=prof_rows,
        )
