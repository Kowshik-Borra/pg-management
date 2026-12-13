import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.auth import OwnerProfile, User
from app.models.property import PGProperty
from app.models.tenant import BedAllocation, Tenant


class AdminRepository:
    """Database queries for Super Admin platform overview, owners, and users."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_dashboard_stats(self) -> dict[str, int]:
        total_owners = int(self.db.scalar(select(func.count(OwnerProfile.id))) or 0)
        pending_owners = int(
            self.db.scalar(
                select(func.count(OwnerProfile.id)).where(OwnerProfile.approval_status == "PENDING")
            )
            or 0
        )
        approved_owners = int(
            self.db.scalar(
                select(func.count(OwnerProfile.id)).where(OwnerProfile.approval_status == "APPROVED")
            )
            or 0
        )
        suspended_owners = int(
            self.db.scalar(
                select(func.count(OwnerProfile.id)).where(OwnerProfile.approval_status == "SUSPENDED")
            )
            or 0
        )
        total_properties = int(self.db.scalar(select(func.count(PGProperty.id))) or 0)
        total_tenants = int(self.db.scalar(select(func.count(Tenant.id))) or 0)
        active_allocations = int(
            self.db.scalar(
                select(func.count(BedAllocation.id)).where(BedAllocation.status == "ACTIVE")
            )
            or 0
        )
        total_users = int(self.db.scalar(select(func.count(User.id))) or 0)

        return {
            "total_owners": total_owners,
            "pending_owners": pending_owners,
            "approved_owners": approved_owners,
            "suspended_owners": suspended_owners,
            "total_properties": total_properties,
            "total_tenants": total_tenants,
            "active_allocations": active_allocations,
            "total_users": total_users,
        }

    def list_owners(
        self,
        *,
        offset: int,
        limit: int,
        approval_status: str | None = None,
    ) -> tuple[list[tuple[OwnerProfile, User]], int]:
        stmt = select(OwnerProfile, User).join(User, OwnerProfile.user_id == User.id)
        if approval_status is not None:
            stmt = stmt.where(OwnerProfile.approval_status == approval_status)

        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        rows = list(
            self.db.execute(
                stmt.order_by(OwnerProfile.created_at.desc()).offset(offset).limit(limit)
            ).all()
        )
        return [(row[0], row[1]) for row in rows], total

    def get_owner_with_user(self, owner_id: uuid.UUID) -> tuple[OwnerProfile, User] | None:
        row = self.db.execute(
            select(OwnerProfile, User)
            .join(User, OwnerProfile.user_id == User.id)
            .where(OwnerProfile.id == owner_id)
        ).first()
        if row is None:
            return None
        return row[0], row[1]

    def list_users(
        self,
        *,
        offset: int,
        limit: int,
        role: str | None = None,
        status: str | None = None,
    ) -> tuple[list[User], int]:
        stmt = select(User)
        if role is not None:
            stmt = stmt.where(User.role == role)
        if status is not None:
            stmt = stmt.where(User.status == status)

        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        users = list(
            self.db.scalars(
                stmt.order_by(User.created_at.desc()).offset(offset).limit(limit)
            ).all()
        )
        return users, total
