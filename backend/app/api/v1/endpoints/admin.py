import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, require_roles
from app.database.connection import get_db
from app.schemas.admin import (
    AdminUserOut,
    AuditLogOut,
    DashboardStatsOut,
    OwnerStatusActionRequest,
    OwnerSummaryOut,
)
from app.schemas.common import ApiResponse, PaginationParams
from app.schemas.dashboard import AdminPropertyOut
from app.services.admin_service import AdminService
from app.services.dashboard_service import DashboardService

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_roles("SUPER_ADMIN"))],
)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/dashboard", response_model=ApiResponse[DashboardStatsOut])
def get_dashboard_stats(
    identity: AuthenticatedIdentity = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
) -> ApiResponse[DashboardStatsOut]:
    stats = AdminService(db, identity).get_dashboard_stats()
    return ApiResponse(success=True, message="Dashboard stats fetched", data=stats)


@router.get("/owners", response_model=ApiResponse[list[OwnerSummaryOut]])
def list_owners(
    pagination: PaginationParams = Depends(),
    approval_status: str | None = Query(default=None),
    identity: AuthenticatedIdentity = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[OwnerSummaryOut]]:
    items, total = AdminService(db, identity).list_owners(
        offset=pagination.offset,
        limit=pagination.page_size,
        approval_status=approval_status,
    )
    return ApiResponse(
        success=True,
        message="Owners fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.get("/owners/{owner_id}", response_model=ApiResponse[OwnerSummaryOut])
def get_owner(
    owner_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
) -> ApiResponse[OwnerSummaryOut]:
    owner = AdminService(db, identity).get_owner(owner_id)
    return ApiResponse(success=True, message="Owner fetched", data=owner)


@router.post("/owners/{owner_id}/activate", response_model=ApiResponse[OwnerSummaryOut])
def activate_owner(
    owner_id: uuid.UUID,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
) -> ApiResponse[OwnerSummaryOut]:
    owner = AdminService(db, identity).activate_owner(owner_id, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Owner activated", data=owner)


@router.post("/owners/{owner_id}/suspend", response_model=ApiResponse[OwnerSummaryOut])
def suspend_owner(
    owner_id: uuid.UUID,
    request: Request,
    payload: OwnerStatusActionRequest | None = None,
    identity: AuthenticatedIdentity = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
) -> ApiResponse[OwnerSummaryOut]:
    reason = payload.reason if payload else None
    owner = AdminService(db, identity).suspend_owner(
        owner_id,
        reason=reason,
        ip_address=_client_ip(request),
    )
    return ApiResponse(success=True, message="Owner suspended", data=owner)


@router.get("/properties", response_model=ApiResponse[list[AdminPropertyOut]])
def list_all_properties(
    pagination: PaginationParams = Depends(),
    identity: AuthenticatedIdentity = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[AdminPropertyOut]]:
    items, total = DashboardService(db, identity).list_admin_properties(
        offset=pagination.offset,
        limit=pagination.page_size,
    )
    return ApiResponse(
        success=True,
        message="Platform properties fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.get("/users", response_model=ApiResponse[list[AdminUserOut]])
def list_users(
    pagination: PaginationParams = Depends(),
    role: str | None = Query(default=None),
    status: str | None = Query(default=None),
    identity: AuthenticatedIdentity = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[AdminUserOut]]:
    items, total = AdminService(db, identity).list_users(
        offset=pagination.offset,
        limit=pagination.page_size,
        role=role,
        status=status,
    )
    return ApiResponse(
        success=True,
        message="Users fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.get("/audit-logs", response_model=ApiResponse[list[AuditLogOut]])
def list_audit_logs(
    pagination: PaginationParams = Depends(),
    owner_id: uuid.UUID | None = Query(default=None),
    actor_user_id: uuid.UUID | None = Query(default=None),
    action: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    identity: AuthenticatedIdentity = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[AuditLogOut]]:
    items, total = AdminService(db, identity).list_audit_logs(
        offset=pagination.offset,
        limit=pagination.page_size,
        owner_id=owner_id,
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
    )
    return ApiResponse(
        success=True,
        message="Audit logs fetched",
        data=items,
        meta=pagination.to_meta(total),
    )
