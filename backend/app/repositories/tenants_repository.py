from collections.abc import Sequence
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.property import Bed, PGProperty, Room
from app.models.tenant import BedAllocation, Tenant
from app.repositories.base import OwnerScopedRepository


class TenantRepository(OwnerScopedRepository[Tenant]):
    """Data-access layer for owner-scoped tenant profiles and stay history."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Tenant)

    def get_by_email_ci(self, owner_id: uuid.UUID, email: str) -> Tenant | None:
        return self.db.scalar(
            select(Tenant).where(
                Tenant.owner_id == owner_id,
                func.lower(Tenant.email) == email.strip().lower(),
            )
        )

    def get_by_user_id_for_owner(self, owner_id: uuid.UUID, user_id: uuid.UUID) -> Tenant | None:
        return self.db.scalar(
            select(Tenant).where(Tenant.owner_id == owner_id, Tenant.user_id == user_id)
        )

    def get_by_phone(self, owner_id: uuid.UUID, phone: str) -> Tenant | None:
        return self.db.scalar(
            select(Tenant).where(Tenant.owner_id == owner_id, Tenant.phone == phone.strip())
        )

    def list_tenants(
        self,
        owner_id: uuid.UUID,
        *,
        offset: int,
        limit: int,
        q: str | None = None,
        status: str | None = None,
    ) -> tuple[list[Tenant], int]:
        stmt = self.scoped_select(owner_id)
        if status:
            stmt = stmt.where(Tenant.status == status)
        if q:
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    Tenant.full_name.ilike(pattern),
                    Tenant.email.ilike(pattern),
                    Tenant.phone.ilike(pattern),
                )
            )
        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(Tenant.created_at.desc()).offset(offset).limit(limit)
            ).all()
        )
        return items, total

    def get_stays_for_tenant(
        self,
        *,
        tenant_id: uuid.UUID | Sequence[uuid.UUID],
        owner_id: uuid.UUID | None = None,
        active_only: bool = False,
    ) -> list[tuple[BedAllocation, PGProperty, Room, Bed]]:
        tids = [tenant_id] if isinstance(tenant_id, uuid.UUID) else list(tenant_id)
        if not tids:
            return []
        stmt = (
            select(BedAllocation, PGProperty, Room, Bed)
            .join(PGProperty, BedAllocation.property_id == PGProperty.id)
            .join(Bed, BedAllocation.bed_id == Bed.id)
            .join(Room, Bed.room_id == Room.id)
            .where(BedAllocation.tenant_id.in_(tids))
        )
        if owner_id is not None:
            stmt = stmt.where(BedAllocation.owner_id == owner_id)
        if active_only:
            stmt = stmt.where(BedAllocation.status == "ACTIVE")
        stmt = stmt.order_by(BedAllocation.start_date.desc(), BedAllocation.created_at.desc())
        rows = list(self.db.execute(stmt).all())
        return [(r[0], r[1], r[2], r[3]) for r in rows]
