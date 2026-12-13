import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, require_roles
from app.database.connection import get_db
from app.schemas.common import ApiResponse, PaginationParams
from app.schemas.deposits import (
    DepositCreate,
    DepositDeductionCreate,
    DepositOut,
    DepositRefundCreate,
    DepositTransactionOut,
)
from app.services.deposits_service import DepositService

router = APIRouter(prefix="/deposits", tags=["deposits"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("", response_model=ApiResponse[DepositOut], status_code=status.HTTP_201_CREATED)
def create_deposit(
    payload: DepositCreate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[DepositOut]:
    dep = DepositService(db, identity).create_deposit(payload, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Deposit recorded", data=dep)


@router.get("", response_model=ApiResponse[list[DepositOut]])
def list_deposits(
    pagination: PaginationParams = Depends(),
    property_id: uuid.UUID | None = Query(default=None),
    tenant_id: uuid.UUID | None = Query(default=None),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[DepositOut]]:
    items, total = DepositService(db, identity).list_deposits(
        offset=pagination.offset,
        limit=pagination.page_size,
        property_id=property_id,
        tenant_id=tenant_id,
    )
    return ApiResponse(
        success=True,
        message="Deposits fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.get("/me", response_model=ApiResponse[list[DepositOut]])
def list_my_deposits(
    identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[DepositOut]]:
    items = DepositService(db, identity).list_my_deposits_as_tenant()
    return ApiResponse(success=True, message="My deposits fetched", data=items)


@router.post("/{deposit_id}/deductions", response_model=ApiResponse[DepositTransactionOut], status_code=status.HTTP_201_CREATED)
def record_deduction(
    deposit_id: uuid.UUID,
    payload: DepositDeductionCreate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[DepositTransactionOut]:
    txn = DepositService(db, identity).record_deduction(
        deposit_id,
        payload,
        ip_address=_client_ip(request),
    )
    return ApiResponse(success=True, message="Deduction recorded", data=txn)


@router.post("/{deposit_id}/refunds", response_model=ApiResponse[DepositTransactionOut], status_code=status.HTTP_201_CREATED)
def record_deposit_refund(
    deposit_id: uuid.UUID,
    payload: DepositRefundCreate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[DepositTransactionOut]:
    txn = DepositService(db, identity).record_refund(
        deposit_id,
        payload,
        ip_address=_client_ip(request),
    )
    return ApiResponse(success=True, message="Deposit refund recorded", data=txn)


@router.get("/{deposit_id}/transactions", response_model=ApiResponse[list[DepositTransactionOut]])
def list_deposit_transactions(
    deposit_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[DepositTransactionOut]]:
    txns = DepositService(db, identity).list_transactions(deposit_id)
    return ApiResponse(success=True, message="Deposit transactions fetched", data=txns)
