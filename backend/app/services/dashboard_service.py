from datetime import date

from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.exceptions import ForbiddenError
from app.repositories.dashboard_repository import DashboardRepository
from app.schemas.dashboard import AdminDashboardOut, AdminPropertyOut, OwnerDashboardOut, TenantDashboardOut
from app.schemas.rent import RentInvoiceOut, RentPaymentOut
from app.services.isolation import get_optional_tenant_context, require_owner_context
from app.services.tenants_service import TenantService


class DashboardService:
    """Role-specific dashboard metrics and summaries."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        self.db = db
        self.identity = identity
        self.repo = DashboardRepository(db)

    def get_owner_dashboard(self, *, as_of: date | None = None) -> OwnerDashboardOut:
        ctx = require_owner_context(self.identity)
        return OwnerDashboardOut(**self.repo.get_owner_dashboard(ctx.owner_id, as_of=as_of))

    def get_tenant_dashboard(self) -> TenantDashboardOut:
        ctx = get_optional_tenant_context(self.identity)
        data = self.repo.get_tenant_dashboard(
            ctx.tenant_ids if ctx is not None else None,
            user_id=self.identity.user_id,
        )
        stay_tuple = data["current_stay"]
        stay_out = TenantService._to_stay_out(*stay_tuple) if stay_tuple is not None else None
        inv = data["next_due_invoice"]
        return TenantDashboardOut(
            onboarding_state=data["onboarding_state"],  # type: ignore[arg-type]
            has_tenant_profile=bool(data["has_tenant_profile"]),
            current_stay=stay_out,
            next_due_invoice=RentInvoiceOut.model_validate(inv) if inv is not None else None,
            recent_payments=[RentPaymentOut.model_validate(p) for p in data["recent_payments"]],  # type: ignore[arg-type]
        )

    def get_admin_dashboard(self) -> AdminDashboardOut:
        if self.identity.role != "SUPER_ADMIN":
            raise ForbiddenError("Super Admin access required", error_code="INSUFFICIENT_ROLE")
        return AdminDashboardOut(**self.repo.get_admin_dashboard())

    def list_admin_properties(self, *, offset: int, limit: int) -> tuple[list[AdminPropertyOut], int]:
        if self.identity.role != "SUPER_ADMIN":
            raise ForbiddenError("Super Admin access required", error_code="INSUFFICIENT_ROLE")
        rows, total = self.repo.list_all_properties_admin(offset=offset, limit=limit)
        items = [
            AdminPropertyOut(
                id=prop.id,
                owner_id=prop.owner_id,
                business_name=biz_name,
                name=prop.name,
                property_type=prop.property_type,
                status=prop.status,
                city=prop.city,
                state=prop.state,
                created_at=prop.created_at,
            )
            for prop, biz_name in rows
        ]
        return items, total
