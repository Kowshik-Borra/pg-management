from datetime import date, datetime, timezone
from decimal import Decimal
import uuid

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.discovery import PropertyAmenity, PropertyListing
from app.models.property import Bed, PGProperty, PropertyImage, Room


class DiscoveryRepository:
    """Data-access layer for owner public listings, structured amenities, and public search."""

    def __init__(self, db: Session) -> None:
        self.db = db

    # --- Owner-Scoped Listing & Amenity Queries ---

    def get_property_for_owner_or_404(self, property_id: uuid.UUID, owner_id: uuid.UUID) -> PGProperty:
        prop = self.db.scalar(
            select(PGProperty).where(PGProperty.id == property_id, PGProperty.owner_id == owner_id)
        )
        if prop is None:
            raise NotFoundError("Property not found")
        return prop

    def get_listing_by_property(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> PropertyListing | None:
        return self.db.scalar(
            select(PropertyListing).where(
                PropertyListing.owner_id == owner_id,
                PropertyListing.property_id == property_id,
            )
        )

    def get_or_create_listing(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> PropertyListing:
        listing = self.get_listing_by_property(owner_id, property_id)
        if listing is None:
            listing = PropertyListing(
                owner_id=owner_id,
                property_id=property_id,
                is_published=False,
                food_availability="NOT_AVAILABLE",
                food_monthly_charge=Decimal("0.00"),
            )
            self.db.add(listing)
            self.db.flush()
        return listing

    def list_amenities(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> list[PropertyAmenity]:
        return list(
            self.db.scalars(
                select(PropertyAmenity)
                .where(PropertyAmenity.owner_id == owner_id, PropertyAmenity.property_id == property_id)
                .order_by(PropertyAmenity.category.asc(), PropertyAmenity.label.asc())
            ).all()
        )

    def replace_amenities(
        self,
        owner_id: uuid.UUID,
        property_id: uuid.UUID,
        items: list[dict[str, str]],
    ) -> list[PropertyAmenity]:
        self.db.execute(
            delete(PropertyAmenity).where(
                PropertyAmenity.owner_id == owner_id,
                PropertyAmenity.property_id == property_id,
            )
        )
        seen_codes: set[str] = set()
        created: list[PropertyAmenity] = []
        for item in items:
            code = item["code"].strip().upper()
            if code in seen_codes:
                continue
            seen_codes.add(code)
            row = PropertyAmenity(
                owner_id=owner_id,
                property_id=property_id,
                code=code,
                label=item["label"].strip(),
                category=item["category"],
            )
            self.db.add(row)
            created.append(row)
        self.db.flush()
        return created

    def count_bookable_beds(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> int:
        return int(
            self.db.scalar(
                select(func.count(Bed.id))
                .join(Room, (Bed.room_id == Room.id) & (Bed.owner_id == Room.owner_id))
                .where(
                    Bed.owner_id == owner_id,
                    Bed.property_id == property_id,
                    Bed.is_active.is_(True),
                    Room.is_active.is_(True),
                    Bed.status != "MAINTENANCE",
                )
            )
            or 0
        )

    def unpublish_if_exists(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> None:
        listing = self.get_listing_by_property(owner_id, property_id)
        if listing is not None and listing.is_published:
            listing.is_published = False

    # --- Public Read Queries (must execute under PUBLIC RLS context) ---

    def _base_public_property_query(
        self,
        *,
        q: str | None = None,
        city: str | None = None,
        locality: str | None = None,
        pg_type: str | None = None,
        food_availability: str | None = None,
        min_rent: Decimal | None = None,
        max_rent: Decimal | None = None,
        room_type: str | None = None,
        amenity_codes: list[str] | None = None,
        move_in_date: date | None = None,
        end_date: date | None = None,
    ):
        stmt = (
            select(PGProperty, PropertyListing)
            .join(PropertyListing, PropertyListing.property_id == PGProperty.id)
            .where(PropertyListing.is_published.is_(True))
        )

        if q:
            like_q = f"%{q.strip()}%"
            stmt = stmt.where(
                or_(
                    PGProperty.name.ilike(like_q),
                    PGProperty.city.ilike(like_q),
                    PGProperty.address_line1.ilike(like_q),
                    func.coalesce(PropertyListing.locality, "").ilike(like_q),
                )
            )
        if city:
            stmt = stmt.where(PGProperty.city.ilike(f"%{city.strip()}%"))
        if locality:
            like_loc = f"%{locality.strip()}%"
            stmt = stmt.where(
                or_(
                    func.coalesce(PropertyListing.locality, "").ilike(like_loc),
                    PGProperty.address_line1.ilike(like_loc),
                )
            )
        if pg_type:
            stmt = stmt.where(PGProperty.property_type == pg_type)
        if food_availability:
            stmt = stmt.where(PropertyListing.food_availability == food_availability)

        if min_rent is not None or max_rent is not None or room_type is not None or move_in_date is not None:
            bed_conditions = [
                Bed.property_id == PGProperty.id,
                Bed.is_active.is_(True),
                Room.is_active.is_(True),
                Bed.status != "MAINTENANCE",
            ]
            if room_type:
                bed_conditions.append(Room.room_type == room_type)
            if min_rent is not None:
                bed_conditions.append(Bed.monthly_rent >= min_rent)
            if max_rent is not None:
                bed_conditions.append(Bed.monthly_rent <= max_rent)
            if move_in_date is not None:
                bed_conditions.append(
                    func.app_public_is_bed_available(Bed.id, move_in_date, end_date).is_(True)
                )

            bed_exists = (
                select(Bed.id)
                .join(Room, Bed.room_id == Room.id)
                .where(*bed_conditions)
                .exists()
            )
            stmt = stmt.where(bed_exists)

        if amenity_codes:
            for code in amenity_codes:
                clean = code.strip().upper()
                if not clean:
                    continue
                am_exists = (
                    select(PropertyAmenity.id)
                    .where(
                        PropertyAmenity.property_id == PGProperty.id,
                        PropertyAmenity.code == clean,
                    )
                    .exists()
                )
                stmt = stmt.where(am_exists)

        return stmt

    def list_public_properties(
        self,
        *,
        offset: int,
        limit: int,
        q: str | None = None,
        city: str | None = None,
        locality: str | None = None,
        pg_type: str | None = None,
        food_availability: str | None = None,
        min_rent: Decimal | None = None,
        max_rent: Decimal | None = None,
        room_type: str | None = None,
        amenity_codes: list[str] | None = None,
        move_in_date: date | None = None,
        end_date: date | None = None,
    ) -> tuple[list[tuple[PGProperty, PropertyListing]], int]:
        stmt = self._base_public_property_query(
            q=q,
            city=city,
            locality=locality,
            pg_type=pg_type,
            food_availability=food_availability,
            min_rent=min_rent,
            max_rent=max_rent,
            room_type=room_type,
            amenity_codes=amenity_codes,
            move_in_date=move_in_date,
            end_date=end_date,
        )
        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        rows = list(
            self.db.execute(
                stmt.order_by(
                    PropertyListing.published_at.desc().nullslast(),
                    PGProperty.created_at.desc(),
                )
                .offset(offset)
                .limit(limit)
            ).all()
        )
        return [(r[0], r[1]) for r in rows], total

    def get_public_property_by_slug(self, slug: str) -> tuple[PGProperty, PropertyListing] | None:
        row = self.db.execute(
            select(PGProperty, PropertyListing)
            .join(PropertyListing, PropertyListing.property_id == PGProperty.id)
            .where(PGProperty.slug == slug, PropertyListing.is_published.is_(True))
        ).first()
        if row is None:
            return None
        return row[0], row[1]

    def get_public_images(self, property_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[PropertyImage]]:
        if not property_ids:
            return {}
        rows = list(
            self.db.scalars(
                select(PropertyImage)
                .where(PropertyImage.property_id.in_(property_ids))
                .order_by(PropertyImage.is_primary.desc(), PropertyImage.display_order.asc(), PropertyImage.created_at.asc())
            ).all()
        )
        grouped: dict[uuid.UUID, list[PropertyImage]] = {pid: [] for pid in property_ids}
        for img in rows:
            grouped[img.property_id].append(img)
        return grouped

    def get_public_amenities(self, property_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[PropertyAmenity]]:
        if not property_ids:
            return {}
        rows = list(
            self.db.scalars(
                select(PropertyAmenity)
                .where(PropertyAmenity.property_id.in_(property_ids))
                .order_by(PropertyAmenity.category.asc(), PropertyAmenity.label.asc())
            ).all()
        )
        grouped: dict[uuid.UUID, list[PropertyAmenity]] = {pid: [] for pid in property_ids}
        for item in rows:
            grouped[item.property_id].append(item)
        return grouped

    def get_public_bed_availability_summary(
        self,
        property_ids: list[uuid.UUID],
        *,
        start_date: date,
        end_date: date | None = None,
    ) -> dict[uuid.UUID, list[dict]]:
        """
        Compute live room-sharing and bed availability counts for published properties
        using the database function backed by beds + bed_allocations.
        """
        if not property_ids:
            return {}

        is_avail_expr = func.app_public_is_bed_available(Bed.id, start_date, end_date).label("is_avail")
        rows = self.db.execute(
            select(
                Bed.property_id,
                Room.id.label("room_id"),
                Room.room_type,
                Room.security_deposit,
                Bed.monthly_rent,
                is_avail_expr,
            )
            .join(Room, Bed.room_id == Room.id)
            .where(
                Bed.property_id.in_(property_ids),
                Bed.is_active.is_(True),
                Room.is_active.is_(True),
                Bed.status != "MAINTENANCE",
            )
        ).all()

        grouped: dict[uuid.UUID, dict[str, dict]] = {pid: {} for pid in property_ids}
        room_sets: dict[tuple[uuid.UUID, str], set[uuid.UUID]] = {}

        for pid, room_id, room_type, deposit, rent, is_avail in rows:
            bucket = grouped[pid].setdefault(
                room_type,
                {
                    "room_type": room_type,
                    "room_count": 0,
                    "total_beds": 0,
                    "available_beds": 0,
                    "min_monthly_rent": None,
                    "max_monthly_rent": None,
                    "min_security_deposit": None,
                },
            )
            key = (pid, room_type)
            room_sets.setdefault(key, set()).add(room_id)
            bucket["room_count"] = len(room_sets[key])
            bucket["total_beds"] += 1
            if bool(is_avail):
                bucket["available_beds"] += 1
            if bucket["min_monthly_rent"] is None or rent < bucket["min_monthly_rent"]:
                bucket["min_monthly_rent"] = rent
            if bucket["max_monthly_rent"] is None or rent > bucket["max_monthly_rent"]:
                bucket["max_monthly_rent"] = rent
            if bucket["min_security_deposit"] is None or deposit < bucket["min_security_deposit"]:
                bucket["min_security_deposit"] = deposit

        return {pid: list(buckets.values()) for pid, buckets in grouped.items()}
