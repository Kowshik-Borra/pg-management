import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, require_roles
from app.database.connection import get_db
from app.schemas.common import ApiResponse, PaginationParams
from app.schemas.tenants import (
    StaySummaryOut,
    TenantActivationInviteOut,
    TenantCreate,
    TenantOut,
    TenantUpdate,
)
from app.services.tenants_service import TenantService

router = APIRouter(prefix="/tenants", tags=["tenants"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("", response_model=ApiResponse[TenantOut], status_code=status.HTTP_201_CREATED)
def create_tenant(
    payload: TenantCreate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[TenantOut]:
    tenant = TenantService(db, identity).create_tenant(payload, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Tenant profile ready", data=tenant)


@router.get("", response_model=ApiResponse[list[TenantOut]])
def list_tenants(
    pagination: PaginationParams = Depends(),
    q: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[TenantOut]]:
    items, total = TenantService(db, identity).list_tenants(
        offset=pagination.offset,
        limit=pagination.page_size,
        q=q,
        status=status_filter,
    )
    return ApiResponse(
        success=True,
        message="Tenants fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.get("/me/stays", response_model=ApiResponse[list[StaySummaryOut]])
def get_my_stays(
    identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[StaySummaryOut]]:
    stays = TenantService(db, identity).get_my_stays_as_tenant()
    return ApiResponse(success=True, message="Tenant stays fetched", data=stays)


@router.get("/{tenant_id}", response_model=ApiResponse[TenantOut])
def get_tenant(
    tenant_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[TenantOut]:
    tenant = TenantService(db, identity).get_tenant(tenant_id)
    return ApiResponse(success=True, message="Tenant fetched", data=tenant)


@router.post("/{tenant_id}/activation-invite", response_model=ApiResponse[TenantActivationInviteOut])
def issue_tenant_activation_invite(
    tenant_id: uuid.UUID,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[TenantActivationInviteOut]:
    invite = TenantService(db, identity).issue_activation_invite(
        tenant_id, ip_address=_client_ip(request)
    )
    return ApiResponse(success=True, message="Tenant activation invite generated", data=invite)


@router.put("/{tenant_id}", response_model=ApiResponse[TenantOut])
def update_tenant(
    tenant_id: uuid.UUID,
    payload: TenantUpdate,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[TenantOut]:
    tenant = TenantService(db, identity).update_tenant(tenant_id, payload)
    return ApiResponse(success=True, message="Tenant updated", data=tenant)


@router.get("/{tenant_id}/active-stay", response_model=ApiResponse[StaySummaryOut | None])
def get_tenant_active_stay(
    tenant_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[StaySummaryOut | None]:
    stay = TenantService(db, identity).get_active_stay(tenant_id)
    return ApiResponse(success=True, message="Active stay fetched", data=stay)


@router.get("/{tenant_id}/stays", response_model=ApiResponse[list[StaySummaryOut]])
def get_tenant_stay_history(
    tenant_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[StaySummaryOut]]:
    stays = TenantService(db, identity).get_stay_history(tenant_id)
    return ApiResponse(success=True, message="Stay history fetched", data=stays)
