from collections.abc import Sequence
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.auth import User
from app.models.operations import Complaint, ComplaintUpdate
from app.models.property import Bed, PGProperty, Room
from app.models.tenant import BedAllocation, Tenant
from app.repositories.base import OwnerScopedRepository


class ComplaintRepository(OwnerScopedRepository[Complaint]):
    """Data access layer for tenant-filed and owner-resolved complaints."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Complaint)

    def list_eligible_stays_for_tenant_ids(
        self, tenant_ids: Sequence[uuid.UUID]
    ) -> list[tuple[BedAllocation, PGProperty, Room]]:
        if not tenant_ids:
            return []
        stmt = (
            select(BedAllocation, PGProperty, Room)
            .join(PGProperty, PGProperty.id == BedAllocation.property_id)
            .join(Bed, Bed.id == BedAllocation.bed_id)
            .join(Room, Room.id == Bed.room_id)
            .where(
                BedAllocation.tenant_id.in_(tuple(tenant_ids)),
                BedAllocation.status.in_(("ACTIVE", "RESERVED")),
            )
            .order_by(BedAllocation.created_at.desc())
        )
        return list(self.db.execute(stmt).all())

    def list_for_tenant_ids(
        self,
        *,
        tenant_ids: Sequence[uuid.UUID],
        status: str | None = None,
        priority: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Complaint], int]:
        if not tenant_ids:
            return [], 0
        id_tuple = tuple(tenant_ids)
        stmt = (
            select(Complaint)
            .options(selectinload(Complaint.updates))
            .where(Complaint.tenant_id.in_(id_tuple))
        )
        count_stmt = (
            select(func.count()).select_from(Complaint).where(Complaint.tenant_id.in_(id_tuple))
        )
        if status:
            stmt = stmt.where(Complaint.status == status)
            count_stmt = count_stmt.where(Complaint.status == status)
        if priority:
            stmt = stmt.where(Complaint.priority == priority)
            count_stmt = count_stmt.where(Complaint.priority == priority)
        total = int(self.db.scalar(count_stmt) or 0)
        rows = list(
            self.db.scalars(
                stmt.order_by(Complaint.created_at.desc(), Complaint.id.desc())
                .offset(offset)
                .limit(limit)
            )
        )
        return rows, total

    def get_for_tenant_ids(
        self, complaint_id: uuid.UUID, tenant_ids: Sequence[uuid.UUID]
    ) -> Complaint | None:
        if not tenant_ids:
            return None
        return self.db.scalar(
            select(Complaint)
            .options(selectinload(Complaint.updates))
            .where(Complaint.id == complaint_id, Complaint.tenant_id.in_(tuple(tenant_ids)))
        )

    def list_for_owner(
        self,
        *,
        owner_id: uuid.UUID,
        property_id: uuid.UUID | None = None,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Complaint], int]:
        stmt = (
            select(Complaint)
            .options(selectinload(Complaint.updates))
            .where(Complaint.owner_id == owner_id)
        )
        count_stmt = (
            select(func.count()).select_from(Complaint).where(Complaint.owner_id == owner_id)
        )
        if property_id is not None:
            stmt = stmt.where(Complaint.property_id == property_id)
            count_stmt = count_stmt.where(Complaint.property_id == property_id)
        if status:
            stmt = stmt.where(Complaint.status == status)
            count_stmt = count_stmt.where(Complaint.status == status)
        if priority:
            stmt = stmt.where(Complaint.priority == priority)
            count_stmt = count_stmt.where(Complaint.priority == priority)
        if category:
            stmt = stmt.where(Complaint.category == category)
            count_stmt = count_stmt.where(Complaint.category == category)

        total = int(self.db.scalar(count_stmt) or 0)
        rows = list(
            self.db.scalars(
                stmt.order_by(Complaint.created_at.desc(), Complaint.id.desc())
                .offset(offset)
                .limit(limit)
            )
        )
        return rows, total

    def get_for_owner_with_updates(self, complaint_id: uuid.UUID, owner_id: uuid.UUID) -> Complaint | None:
        return self.db.scalar(
            select(Complaint)
            .options(selectinload(Complaint.updates))
            .where(Complaint.id == complaint_id, Complaint.owner_id == owner_id)
        )

    def load_display_maps(
        self, complaints: Sequence[Complaint]
    ) -> tuple[dict[uuid.UUID, str], dict[uuid.UUID, str], dict[uuid.UUID, str], dict[uuid.UUID, str]]:
        if not complaints:
            return {}, {}, {}, {}
        prop_ids = {c.property_id for c in complaints}
        tenant_ids = {c.tenant_id for c in complaints}
        room_ids = {c.room_id for c in complaints if c.room_id is not None}
        user_ids = {
            u.updated_by
            for c in complaints
            for u in c.updates
            if u.updated_by is not None
        }

        prop_names = {
            pid: name
            for pid, name in self.db.execute(
                select(PGProperty.id, PGProperty.name).where(PGProperty.id.in_(prop_ids))
            ).all()
        }
        tenant_names = {
            tid: name
            for tid, name in self.db.execute(
                select(Tenant.id, Tenant.full_name).where(Tenant.id.in_(tenant_ids))
            ).all()
        }
        room_numbers = (
            {
                rid: num
                for rid, num in self.db.execute(
                    select(Room.id, Room.room_number).where(Room.id.in_(room_ids))
                ).all()
            }
            if room_ids
            else {}
        )
        user_names = (
            {
                uid: name
                for uid, name in self.db.execute(
                    select(User.id, User.full_name).where(User.id.in_(user_ids))
                ).all()
            }
            if user_ids
            else {}
        )
        return prop_names, tenant_names, room_numbers, user_names
