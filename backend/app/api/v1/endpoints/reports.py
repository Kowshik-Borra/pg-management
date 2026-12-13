from datetime import date
import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, require_roles
from app.database.connection import get_db
from app.schemas.common import ApiResponse
from app.schemas.reports import ExpenseReportOut, RevenueReportOut
from app.services.reports_service import ReportsService

router = APIRouter(
    prefix="/reports",
    tags=["reports"],
    dependencies=[Depends(require_roles("PG_OWNER"))],
)


@router.get("/revenue", response_model=ApiResponse[RevenueReportOut])
def get_revenue_report(
    property_id: uuid.UUID | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[RevenueReportOut]:
    report = ReportsService(db, identity).get_revenue_report(
        property_id=property_id,
        start_date=start_date,
        end_date=end_date,
    )
    return ApiResponse(success=True, message="Revenue report generated", data=report)


@router.get("/expenses", response_model=ApiResponse[ExpenseReportOut])
def get_expense_report(
    property_id: uuid.UUID | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[ExpenseReportOut]:
    report = ReportsService(db, identity).get_expense_report(
        property_id=property_id,
        start_date=start_date,
        end_date=end_date,
    )
    return ApiResponse(success=True, message="Expense & profitability report generated", data=report)


@router.get("/export")
def export_financial_reports(
    property_id: uuid.UUID | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> Response:
    xlsx_bytes = ReportsService(db, identity).export_excel(
        property_id=property_id,
        start_date=start_date,
        end_date=end_date,
    )
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="pg_connect_financial_report.xlsx"'},
    )
