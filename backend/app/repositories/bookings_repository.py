from collections.abc import Sequence
from datetime import date
import uuid

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.property import Bed
from app.models.tenant import BedAllocation, Booking
from app.repositories.base import OwnerScopedRepository


class BookingRepository(OwnerScopedRepository[Booking]):
    """Data-access layer for bookings and bed allocations."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Booking)
        self.allocations = OwnerScopedRepository(db, BedAllocation)

    def list_bookings(
        self,
        owner_id: uuid.UUID,
        *,
        offset: int,
        limit: int,
        property_id: uuid.UUID | None = None,
        status: str | None = None,
    ) -> tuple[list[Booking], int]:
        stmt = self.scoped_select(owner_id)
        if property_id is not None:
            stmt = stmt.where(Booking.property_id == property_id)
        if status is not None:
            stmt = stmt.where(Booking.status == status)
        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(stmt.order_by(Booking.created_at.desc()).offset(offset).limit(limit)).all()
        )
        return items, total

    def list_bookings_for_tenant(self, tenant_id: uuid.UUID | Sequence[uuid.UUID]) -> list[Booking]:
        tids = [tenant_id] if isinstance(tenant_id, uuid.UUID) else list(tenant_id)
        if not tids:
            return []
        return list(
            self.db.scalars(
                select(Booking)
                .where(Booking.tenant_id.in_(tids))
                .order_by(Booking.created_at.desc())
            ).all()
        )

    def list_allocations(
        self,
        owner_id: uuid.UUID,
        *,
        offset: int,
        limit: int,
        property_id: uuid.UUID | None = None,
        status: str | None = None,
    ) -> tuple[list[BedAllocation], int]:
        stmt = self.allocations.scoped_select(owner_id)
        if property_id is not None:
            stmt = stmt.where(BedAllocation.property_id == property_id)
        if status is not None:
            stmt = stmt.where(BedAllocation.status == status)
        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(BedAllocation.created_at.desc()).offset(offset).limit(limit)
            ).all()
        )
        return items, total

    def get_bed_for_update_or_404(self, bed_id: uuid.UUID, owner_id: uuid.UUID) -> Bed:
        bed = self.db.scalar(
            select(Bed)
            .where(Bed.id == bed_id, Bed.owner_id == owner_id)
            .with_for_update()
        )
        if bed is None:
            raise NotFoundError("Bed not found")
        return bed

    def get_allocation_for_update_or_404(self, allocation_id: uuid.UUID, owner_id: uuid.UUID) -> BedAllocation:
        alloc = self.db.scalar(
            select(BedAllocation)
            .where(BedAllocation.id == allocation_id, BedAllocation.owner_id == owner_id)
            .with_for_update()
        )
        if alloc is None:
            raise NotFoundError("Allocation not found")
        return alloc

    def get_allocation_by_booking_id(self, booking_id: uuid.UUID, owner_id: uuid.UUID) -> BedAllocation | None:
        return self.db.scalar(
            select(BedAllocation).where(
                BedAllocation.booking_id == booking_id,
                BedAllocation.owner_id == owner_id,
            )
        )

    def has_overlapping_allocation(
        self,
        *,
        bed_id: uuid.UUID,
        start_date: date,
        end_date: date | None,
        exclude_allocation_id: uuid.UUID | None = None,
    ) -> bool:
        stmt = select(BedAllocation.id).where(
            BedAllocation.bed_id == bed_id,
            BedAllocation.status.in_(("RESERVED", "ACTIVE")),
            text("daterange(bed_allocations.start_date, bed_allocations.end_date, '[)') && daterange(:s_date, :e_date, '[)')"),
        )
        if exclude_allocation_id is not None:
            stmt = stmt.where(BedAllocation.id != exclude_allocation_id)
        return self.db.scalar(stmt.params(s_date=start_date, e_date=end_date)) is not None

    def has_other_active_or_reserved_allocations(
        self,
        *,
        bed_id: uuid.UUID,
        exclude_allocation_id: uuid.UUID,
    ) -> bool:
        return (
            self.db.scalar(
                select(BedAllocation.id)
                .where(
                    BedAllocation.bed_id == bed_id,
                    BedAllocation.id != exclude_allocation_id,
                    BedAllocation.status.in_(("RESERVED", "ACTIVE")),
                )
                .limit(1)
            )
            is not None
        )
