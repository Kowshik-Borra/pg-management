from datetime import date
from decimal import Decimal
import uuid

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.orm import Session

from app.models.property import Bed, Building, Floor, PGProperty, PropertyImage, Room
from app.models.tenant import BedAllocation, Booking
from app.repositories.base import OwnerScopedRepository


class PropertyRepository(OwnerScopedRepository[PGProperty]):
    """Data-access layer for properties, images, buildings, floors, rooms, and beds."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, PGProperty)
        self.buildings = OwnerScopedRepository(db, Building)
        self.floors = OwnerScopedRepository(db, Floor)
        self.rooms = OwnerScopedRepository(db, Room)
        self.beds = OwnerScopedRepository(db, Bed)
        self.images = OwnerScopedRepository(db, PropertyImage)

    def get_property_by_name_ci(self, owner_id: uuid.UUID, name: str) -> PGProperty | None:
        return self.db.scalar(
            select(PGProperty).where(
                PGProperty.owner_id == owner_id,
                func.lower(PGProperty.name) == name.strip().lower(),
            )
        )

    def list_properties(
        self,
        owner_id: uuid.UUID,
        *,
        offset: int,
        limit: int,
        q: str | None = None,
        status: str | None = None,
    ) -> tuple[list[PGProperty], int]:
        stmt = self.scoped_select(owner_id)
        if status:
            stmt = stmt.where(PGProperty.status == status)
        if q:
            pattern = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    PGProperty.name.ilike(pattern),
                    PGProperty.city.ilike(pattern),
                )
            )
        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(PGProperty.created_at.desc()).offset(offset).limit(limit)
            ).all()
        )
        return items, total

    def get_bed_counts_by_property(self, owner_id: uuid.UUID, property_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, int]]:
        if not property_ids:
            return {}
        rows = self.db.execute(
            select(Bed.property_id, Bed.status, func.count(Bed.id))
            .where(Bed.owner_id == owner_id, Bed.property_id.in_(property_ids))
            .group_by(Bed.property_id, Bed.status)
        ).all()
        counts: dict[uuid.UUID, dict[str, int]] = {
            pid: {
                "total_beds": 0,
                "available_beds": 0,
                "reserved_beds": 0,
                "occupied_beds": 0,
                "maintenance_beds": 0,
            }
            for pid in property_ids
        }
        status_key = {
            "AVAILABLE": "available_beds",
            "RESERVED": "reserved_beds",
            "OCCUPIED": "occupied_beds",
            "MAINTENANCE": "maintenance_beds",
        }
        for pid, bed_status, cnt in rows:
            c = int(cnt)
            counts[pid]["total_beds"] += c
            if bed_status in status_key:
                counts[pid][status_key[bed_status]] += c
        return counts

    def count_property_beds(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> int:
        return int(
            self.db.scalar(
                select(func.count(Bed.id)).where(Bed.owner_id == owner_id, Bed.property_id == property_id)
            )
            or 0
        )

    def has_active_allocations_or_bookings(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> bool:
        alloc = self.db.scalar(
            select(BedAllocation.id)
            .where(
                BedAllocation.owner_id == owner_id,
                BedAllocation.property_id == property_id,
                BedAllocation.status.in_(("RESERVED", "ACTIVE")),
            )
            .limit(1)
        )
        if alloc is not None:
            return True
        booking = self.db.scalar(
            select(Booking.id)
            .where(
                Booking.owner_id == owner_id,
                Booking.property_id == property_id,
                Booking.status.in_(("PENDING", "APPROVED", "CONFIRMED")),
            )
            .limit(1)
        )
        return booking is not None

    def list_property_images(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> list[PropertyImage]:
        return list(
            self.db.scalars(
                select(PropertyImage)
                .where(PropertyImage.owner_id == owner_id, PropertyImage.property_id == property_id)
                .order_by(PropertyImage.display_order.asc(), PropertyImage.created_at.asc())
            ).all()
        )

    def clear_primary_image(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> None:
        self.db.execute(
            update(PropertyImage)
            .where(
                PropertyImage.owner_id == owner_id,
                PropertyImage.property_id == property_id,
                PropertyImage.is_primary.is_(True),
            )
            .values(is_primary=False)
        )

    def list_buildings(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> list[Building]:
        return list(
            self.db.scalars(
                select(Building)
                .where(Building.owner_id == owner_id, Building.property_id == property_id)
                .order_by(Building.name.asc())
            ).all()
        )

    def list_floors(self, owner_id: uuid.UUID, building_id: uuid.UUID) -> list[Floor]:
        return list(
            self.db.scalars(
                select(Floor)
                .where(Floor.owner_id == owner_id, Floor.building_id == building_id)
                .order_by(Floor.floor_number.asc())
            ).all()
        )

    def list_rooms_by_property(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> list[Room]:
        return list(
            self.db.scalars(
                select(Room)
                .where(Room.owner_id == owner_id, Room.property_id == property_id)
                .order_by(Room.room_number.asc())
            ).all()
        )

    def list_rooms_by_floor(self, owner_id: uuid.UUID, floor_id: uuid.UUID) -> list[Room]:
        return list(
            self.db.scalars(
                select(Room)
                .where(Room.owner_id == owner_id, Room.floor_id == floor_id)
                .order_by(Room.room_number.asc())
            ).all()
        )

    def count_beds_in_room(self, owner_id: uuid.UUID, room_id: uuid.UUID) -> int:
        return int(
            self.db.scalar(
                select(func.count(Bed.id)).where(Bed.owner_id == owner_id, Bed.room_id == room_id)
            )
            or 0
        )

    def list_beds_by_room(self, owner_id: uuid.UUID, room_id: uuid.UUID) -> list[Bed]:
        return list(
            self.db.scalars(
                select(Bed)
                .where(Bed.owner_id == owner_id, Bed.room_id == room_id)
                .order_by(Bed.bed_number.asc())
            ).all()
        )

    def bed_has_active_or_reserved_allocation(self, owner_id: uuid.UUID, bed_id: uuid.UUID) -> bool:
        return (
            self.db.scalar(
                select(BedAllocation.id)
                .where(
                    BedAllocation.owner_id == owner_id,
                    BedAllocation.bed_id == bed_id,
                    BedAllocation.status.in_(("RESERVED", "ACTIVE")),
                )
                .limit(1)
            )
            is not None
        )

    def find_available_beds(
        self,
        owner_id: uuid.UUID,
        property_id: uuid.UUID,
        *,
        start_date: date,
        end_date: date | None = None,
        room_type: str | None = None,
        max_rent: Decimal | None = None,
    ) -> list[tuple[Bed, Room, Floor]]:
        overlap_subq = (
            select(BedAllocation.id)
            .where(
                BedAllocation.bed_id == Bed.id,
                BedAllocation.status.in_(("RESERVED", "ACTIVE")),
                text("daterange(bed_allocations.start_date, bed_allocations.end_date, '[)') && daterange(:q_start, :q_end, '[)')"),
            )
            .exists()
        )

        stmt = (
            select(Bed, Room, Floor)
            .join(Room, (Bed.room_id == Room.id) & (Bed.owner_id == Room.owner_id))
            .join(Floor, (Room.floor_id == Floor.id) & (Room.owner_id == Floor.owner_id))
            .where(
                Bed.owner_id == owner_id,
                Bed.property_id == property_id,
                Bed.is_active.is_(True),
                Bed.status != "MAINTENANCE",
                Room.is_active.is_(True),
                ~overlap_subq,
            )
            .params(q_start=start_date, q_end=end_date)
        )

        if room_type:
            stmt = stmt.where(Room.room_type == room_type)
        if max_rent is not None:
            stmt = stmt.where(Bed.monthly_rent <= max_rent)

        rows = list(self.db.execute(stmt.order_by(Floor.floor_number.asc(), Room.room_number.asc(), Bed.bed_number.asc())).all())
        return [(r[0], r[1], r[2]) for r in rows]
