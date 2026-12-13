from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, require_roles
from app.database.connection import get_db
from app.schemas.common import ApiResponse
from app.schemas.dashboard import AdminDashboardOut, OwnerDashboardOut, TenantDashboardOut
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/owner", response_model=ApiResponse[OwnerDashboardOut])
def get_owner_dashboard(
    as_of: date | None = Query(default=None),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[OwnerDashboardOut]:
    data = DashboardService(db, identity).get_owner_dashboard(as_of=as_of)
    return ApiResponse(success=True, message="Owner dashboard fetched", data=data)


@router.get("/tenant", response_model=ApiResponse[TenantDashboardOut])
def get_tenant_dashboard(
    identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
    db: Session = Depends(get_db),
) -> ApiResponse[TenantDashboardOut]:
    data = DashboardService(db, identity).get_tenant_dashboard()
    return ApiResponse(success=True, message="Tenant dashboard fetched", data=data)


@router.get("/admin", response_model=ApiResponse[AdminDashboardOut])
def get_admin_dashboard(
    identity: AuthenticatedIdentity = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
) -> ApiResponse[AdminDashboardOut]:
    data = DashboardService(db, identity).get_admin_dashboard()
    return ApiResponse(success=True, message="Admin dashboard fetched", data=data)
