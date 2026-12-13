from datetime import datetime, timezone
import uuid

from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.exceptions import ForbiddenError, NotFoundError
from app.models.auth import OwnerProfile, User
from app.repositories.admin_repository import AdminRepository
from app.repositories.auth_repository import AuthRepository
from app.schemas.admin import AdminUserOut, AuditLogOut, DashboardStatsOut, OwnerSummaryOut
from app.services.audit_service import AuditService


class AdminService:
    """Super Admin operations for platform visibility, owner governance, and audit inspection."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        if identity.role != "SUPER_ADMIN":
            raise ForbiddenError("Super Admin access required", error_code="INSUFFICIENT_ROLE")
        self.db = db
        self.identity = identity
        self.repo = AdminRepository(db)
        self.auth_repo = AuthRepository(db)
        self.audit = AuditService(db)

    @staticmethod
    def _to_owner_summary(profile: OwnerProfile, user: User) -> OwnerSummaryOut:
        return OwnerSummaryOut(
            id=profile.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            business_name=profile.business_name,
            city=profile.city,
            state=profile.state,
            approval_status=profile.approval_status,
            user_status=user.status,
            approved_at=profile.approved_at,
            rejection_reason=profile.rejection_reason,
            created_at=profile.created_at,
        )

    def get_dashboard_stats(self) -> DashboardStatsOut:
        return DashboardStatsOut(**self.repo.get_dashboard_stats())

    def list_owners(
        self,
        *,
        offset: int,
        limit: int,
        approval_status: str | None = None,
    ) -> tuple[list[OwnerSummaryOut], int]:
        rows, total = self.repo.list_owners(
            offset=offset,
            limit=limit,
            approval_status=approval_status,
        )
        return [self._to_owner_summary(profile, user) for profile, user in rows], total

    def get_owner(self, owner_id: uuid.UUID) -> OwnerSummaryOut:
        row = self.repo.get_owner_with_user(owner_id)
        if row is None:
            raise NotFoundError("Owner not found")
        profile, user = row
        return self._to_owner_summary(profile, user)

    def activate_owner(
        self,
        owner_id: uuid.UUID,
        *,
        ip_address: str | None = None,
    ) -> OwnerSummaryOut:
        row = self.repo.get_owner_with_user(owner_id)
        if row is None:
            raise NotFoundError("Owner not found")
        profile, user = row

        old_values = {
            "approval_status": profile.approval_status,
            "user_status": user.status,
        }
        now = datetime.now(timezone.utc)
        profile.approval_status = "APPROVED"
        profile.approved_by = self.identity.user_id
        profile.approved_at = now
        profile.rejection_reason = None
        user.status = "ACTIVE"
        user.is_active = True

        self.audit.record(
            owner_id=profile.id,
            actor_user_id=self.identity.user_id,
            actor_role=self.identity.role,
            action="OWNER_ACTIVATED",
            entity_type="owner_profiles",
            entity_id=profile.id,
            old_values=old_values,
            new_values={"approval_status": "APPROVED", "user_status": "ACTIVE"},
            ip_address=ip_address,
        )
        self.db.commit()
        return self._to_owner_summary(profile, user)

    def suspend_owner(
        self,
        owner_id: uuid.UUID,
        *,
        reason: str | None = None,
        ip_address: str | None = None,
    ) -> OwnerSummaryOut:
        row = self.repo.get_owner_with_user(owner_id)
        if row is None:
            raise NotFoundError("Owner not found")
        profile, user = row

        old_values = {
            "approval_status": profile.approval_status,
            "user_status": user.status,
        }
        profile.approval_status = "SUSPENDED"
        profile.rejection_reason = reason
        user.status = "SUSPENDED"
        user.is_active = False

        # Immediately invalidate active refresh tokens for the suspended owner.
        self.auth_repo.revoke_all_user_refresh_tokens(user.id)

        self.audit.record(
            owner_id=profile.id,
            actor_user_id=self.identity.user_id,
            actor_role=self.identity.role,
            action="OWNER_SUSPENDED",
            entity_type="owner_profiles",
            entity_id=profile.id,
            old_values=old_values,
            new_values={
                "approval_status": "SUSPENDED",
                "user_status": "SUSPENDED",
                "reason": reason,
            },
            ip_address=ip_address,
        )
        self.db.commit()
        return self._to_owner_summary(profile, user)

    def list_users(
        self,
        *,
        offset: int,
        limit: int,
        role: str | None = None,
        status: str | None = None,
    ) -> tuple[list[AdminUserOut], int]:
        users, total = self.repo.list_users(offset=offset, limit=limit, role=role, status=status)
        return [AdminUserOut.model_validate(u) for u in users], total

    def list_audit_logs(
        self,
        *,
        offset: int,
        limit: int,
        owner_id: uuid.UUID | None = None,
        actor_user_id: uuid.UUID | None = None,
        action: str | None = None,
        entity_type: str | None = None,
    ) -> tuple[list[AuditLogOut], int]:
        logs, total = self.audit.list_audit_logs(
            offset=offset,
            limit=limit,
            owner_id=owner_id,
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
        )
        return [AuditLogOut.model_validate(log) for log in logs], total
