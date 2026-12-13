from datetime import date
import uuid

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, require_roles
from app.database.connection import get_db
from app.schemas.common import ApiResponse, PaginationParams
from app.schemas.expenses import ExpenseCreate, ExpenseOut, ExpenseUpdate, ExpenseVoidRequest
from app.services.expenses_service import ExpenseService

router = APIRouter(
    prefix="/expenses",
    tags=["expenses"],
    dependencies=[Depends(require_roles("PG_OWNER"))],
)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("", response_model=ApiResponse[ExpenseOut], status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: ExpenseCreate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[ExpenseOut]:
    exp = ExpenseService(db, identity).create_expense(payload, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Expense recorded", data=exp)


@router.post("/{expense_id}/receipt", response_model=ApiResponse[ExpenseOut])
def upload_expense_receipt(
    expense_id: uuid.UUID,
    file: UploadFile = File(...),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[ExpenseOut]:
    exp = ExpenseService(db, identity).upload_receipt(expense_id, file)
    return ApiResponse(success=True, message="Expense receipt uploaded", data=exp)


@router.get("/{expense_id}/receipt")
def download_expense_receipt(
    expense_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> FileResponse:
    path, media_type = ExpenseService(db, identity).get_receipt_file(expense_id)
    return FileResponse(path=str(path), media_type=media_type, filename=path.name)


@router.get("", response_model=ApiResponse[list[ExpenseOut]])
def list_expenses(
    pagination: PaginationParams = Depends(),
    property_id: uuid.UUID | None = Query(default=None),
    category: str | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    include_voided: bool = Query(default=False),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[ExpenseOut]]:
    items, total = ExpenseService(db, identity).list_expenses(
        offset=pagination.offset,
        limit=pagination.page_size,
        property_id=property_id,
        category=category,
        start_date=start_date,
        end_date=end_date,
        include_voided=include_voided,
    )
    return ApiResponse(
        success=True,
        message="Expenses fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.put("/{expense_id}", response_model=ApiResponse[ExpenseOut])
def update_expense(
    expense_id: uuid.UUID,
    payload: ExpenseUpdate,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[ExpenseOut]:
    exp = ExpenseService(db, identity).update_expense(expense_id, payload)
    return ApiResponse(success=True, message="Expense updated", data=exp)


@router.post("/{expense_id}/void", response_model=ApiResponse[ExpenseOut])
def void_expense(
    expense_id: uuid.UUID,
    payload: ExpenseVoidRequest,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[ExpenseOut]:
    exp = ExpenseService(db, identity).void_expense(
        expense_id,
        reason=payload.reason,
        ip_address=_client_ip(request),
    )
    return ApiResponse(success=True, message="Expense voided", data=exp)
