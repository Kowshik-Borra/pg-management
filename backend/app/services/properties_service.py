from datetime import date
from decimal import Decimal
import re
import uuid

from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.models.property import Bed, Building, Floor, PGProperty, PropertyImage, Room
from app.repositories.discovery_repository import DiscoveryRepository
from app.repositories.properties_repository import PropertyRepository
from app.schemas.properties import (
    AvailableBedOut,
    BedCountSummary,
    BedCreate,
    BedPatch,
    BuildingCreate,
    FloorCreate,
    PropertyCreate,
    PropertyImageOut,
    PropertyOut,
    PropertyUpdate,
    RoomCreate,
)
from app.services.audit_service import AuditService
from app.services.isolation import require_owner_context
from app.utils.file_upload import IMAGE_MIME_TO_EXT, save_validated_upload

ROOM_TYPE_CAPACITY: dict[str, int] = {
    "SINGLE": 1,
    "DOUBLE": 2,
    "TRIPLE": 3,
}


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-") or "pg"
    return f"{base[:180]}-{uuid.uuid4().hex[:8]}"


class PropertyService:
    """Business logic for properties, hierarchy structure, bed rules, images, and availability."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        self.ctx = require_owner_context(identity)
        self.db = db
        self.identity = identity
        self.repo = PropertyRepository(db)
        self.audit = AuditService(db)

    def _to_property_out(
        self,
        prop: PGProperty,
        *,
        bed_counts: dict[str, int] | None = None,
        images: list[PropertyImage] | None = None,
    ) -> PropertyOut:
        counts = bed_counts or self.repo.get_bed_counts_by_property(self.ctx.owner_id, [prop.id]).get(prop.id, {})
        img_list = images if images is not None else self.repo.list_property_images(self.ctx.owner_id, prop.id)
        return PropertyOut(
            id=prop.id,
            owner_id=prop.owner_id,
            name=prop.name,
            slug=prop.slug,
            property_type=prop.property_type,
            status=prop.status,
            description=prop.description,
            address_line1=prop.address_line1,
            address_line2=prop.address_line2,
            city=prop.city,
            state=prop.state,
            pincode=prop.pincode,
            latitude=prop.latitude,
            longitude=prop.longitude,
            amenities=prop.amenities,
            house_rules=prop.house_rules,
            is_active=prop.is_active,
            bed_counts=BedCountSummary(**counts),
            images=[PropertyImageOut.model_validate(i) for i in img_list],
            created_at=prop.created_at,
            updated_at=prop.updated_at,
        )

    def _ensure_not_archived(self, property_id: uuid.UUID) -> PGProperty:
        prop = self.repo.get_for_owner_or_404(property_id, self.ctx.owner_id, resource_name="Property")
        if prop.status == "ARCHIVED":
            raise ConflictError("Archived properties are read-only", error_code="PROPERTY_ARCHIVED")
        return prop

    def create_property(self, payload: PropertyCreate, *, ip_address: str | None = None) -> PropertyOut:
        if self.repo.get_property_by_name_ci(self.ctx.owner_id, payload.name) is not None:
            raise ConflictError("You already have a property with this name", error_code="DUPLICATE_PROPERTY_NAME")

        prop = PGProperty(
            owner_id=self.ctx.owner_id,
            name=payload.name.strip(),
            slug=_slugify(payload.name),
            property_type=payload.property_type,
            status="DRAFT",
            description=payload.description,
            address_line1=payload.address_line1.strip(),
            address_line2=payload.address_line2,
            city=payload.city.strip(),
            state=payload.state.strip(),
            pincode=payload.pincode.strip(),
            latitude=payload.latitude,
            longitude=payload.longitude,
            amenities=payload.amenities,
            house_rules=payload.house_rules,
            is_active=True,
        )
        self.db.add(prop)
        self.db.flush()
        self.audit.record(
            owner_id=self.ctx.owner_id,
            actor_user_id=self.ctx.user_id,
            actor_role=self.identity.role,
            action="PROPERTY_CREATED",
            entity_type="pg_properties",
            entity_id=prop.id,
            new_values={"name": prop.name, "status": prop.status},
            ip_address=ip_address,
        )
        self.db.flush()
        self.db.refresh(prop)
        self.db.commit()
        return self._to_property_out(prop)

    def list_properties(
        self,
        *,
        offset: int,
        limit: int,
        q: str | None = None,
        status: str | None = None,
    ) -> tuple[list[PropertyOut], int]:
        props, total = self.repo.list_properties(
            self.ctx.owner_id,
            offset=offset,
            limit=limit,
            q=q,
            status=status,
        )
        counts_map = self.repo.get_bed_counts_by_property(self.ctx.owner_id, [p.id for p in props])
        return [
            self._to_property_out(p, bed_counts=counts_map.get(p.id), images=[])
            for p in props
        ], total

    def get_property(self, property_id: uuid.UUID) -> PropertyOut:
        prop = self.repo.get_for_owner_or_404(property_id, self.ctx.owner_id, resource_name="Property")
        return self._to_property_out(prop)

    def update_property(self, property_id: uuid.UUID, payload: PropertyUpdate) -> PropertyOut:
        prop = self._ensure_not_archived(property_id)
        data = payload.model_dump(exclude_unset=True)
        if "name" in data and data["name"] is not None:
            existing = self.repo.get_property_by_name_ci(self.ctx.owner_id, data["name"])
            if existing is not None and existing.id != prop.id:
                raise ConflictError("You already have a property with this name", error_code="DUPLICATE_PROPERTY_NAME")
            data["name"] = data["name"].strip()

        for field, val in data.items():
            setattr(prop, field, val)

        self.db.flush()
        self.db.refresh(prop)
        self.db.commit()
        return self._to_property_out(prop)

    def change_status(
        self,
        property_id: uuid.UUID,
        new_status: str,
        *,
        ip_address: str | None = None,
    ) -> PropertyOut:
        prop = self.repo.get_for_owner_or_404(property_id, self.ctx.owner_id, resource_name="Property")
        old_status = prop.status

        if new_status == "ACTIVE":
            if self.repo.count_property_beds(self.ctx.owner_id, prop.id) < 1:
                raise ValidationAppError(
                    "Cannot activate a property without at least one bed",
                    error_code="NO_BEDS_FOR_ACTIVATION",
                )
            prop.is_active = True
        elif new_status == "ARCHIVED":
            if self.repo.has_active_allocations_or_bookings(self.ctx.owner_id, prop.id):
                raise ConflictError(
                    "Cannot archive property while active allocations or pending/confirmed bookings exist",
                    error_code="PROPERTY_HAS_ACTIVE_STAYS",
                )
            prop.is_active = False
        elif new_status == "DRAFT":
            if self.repo.has_active_allocations_or_bookings(self.ctx.owner_id, prop.id):
                raise ConflictError(
                    "Cannot move property back to DRAFT while active allocations or bookings exist",
                    error_code="PROPERTY_HAS_ACTIVE_STAYS",
                )
            prop.is_active = True

        prop.status = new_status
        if new_status in ("ARCHIVED", "DRAFT"):
            DiscoveryRepository(self.db).unpublish_if_exists(self.ctx.owner_id, prop.id)
        self.audit.record(
            owner_id=self.ctx.owner_id,
            actor_user_id=self.ctx.user_id,
            actor_role=self.identity.role,
            action="PROPERTY_STATUS_CHANGED",
            entity_type="pg_properties",
            entity_id=prop.id,
            old_values={"status": old_status},
            new_values={"status": new_status},
            ip_address=ip_address,
        )
        self.db.flush()
        self.db.refresh(prop)
        self.db.commit()
        return self._to_property_out(prop)

    def delete_property(self, property_id: uuid.UUID, *, ip_address: str | None = None) -> None:
        prop = self.repo.get_for_owner_or_404(property_id, self.ctx.owner_id, resource_name="Property")
        if prop.status != "DRAFT":
            raise ConflictError(
                "Only DRAFT properties can be deleted",
                error_code="PROPERTY_DELETE_REQUIRES_DRAFT",
            )
        self.audit.record(
            owner_id=self.ctx.owner_id,
            actor_user_id=self.ctx.user_id,
            actor_role=self.identity.role,
            action="PROPERTY_DELETED",
            entity_type="pg_properties",
            entity_id=prop.id,
            old_values={"name": prop.name, "status": prop.status},
            ip_address=ip_address,
        )
        self.db.delete(prop)
        self.db.commit()

    def upload_image(
        self,
        property_id: uuid.UUID,
        *,
        file: UploadFile,
        caption: str | None = None,
        is_primary: bool = False,
    ) -> PropertyImageOut:
        self._ensure_not_archived(property_id)
        existing_images = self.repo.list_property_images(self.ctx.owner_id, property_id)
        if len(existing_images) >= 10:
            raise ValidationAppError(
                "A property can have at most 10 images",
                error_code="MAX_PROPERTY_IMAGES_EXCEEDED",
            )

        image_url = save_validated_upload(
            file,
            subdir=f"properties/{property_id}",
            allowed_mimes=IMAGE_MIME_TO_EXT,
        )
        if is_primary or not existing_images:
            self.repo.clear_primary_image(self.ctx.owner_id, property_id)
            effective_primary = True
        else:
            effective_primary = False

        img = PropertyImage(
            owner_id=self.ctx.owner_id,
            property_id=property_id,
            image_url=image_url,
            caption=caption,
            is_primary=effective_primary,
            display_order=len(existing_images),
        )
        self.db.add(img)
        self.db.flush()
        self.db.refresh(img)
        self.db.commit()
        return PropertyImageOut.model_validate(img)

    def delete_image(self, property_id: uuid.UUID, image_id: uuid.UUID) -> None:
        self._ensure_not_archived(property_id)
        img = self.repo.images.get_for_owner_or_404(image_id, self.ctx.owner_id, resource_name="Property image")
        if img.property_id != property_id:
            raise NotFoundError("Property image not found")
        self.db.delete(img)
        self.db.commit()

    def create_building(self, property_id: uuid.UUID, payload: BuildingCreate) -> Building:
        self._ensure_not_archived(property_id)
        building = Building(
            owner_id=self.ctx.owner_id,
            property_id=property_id,
            name=payload.name.strip(),
            code=payload.code,
        )
        self.db.add(building)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Building name already exists in this property", error_code="DUPLICATE_BUILDING") from exc
        self.db.refresh(building)
        self.db.commit()
        return building

    def list_buildings(self, property_id: uuid.UUID) -> list[Building]:
        self.repo.get_for_owner_or_404(property_id, self.ctx.owner_id, resource_name="Property")
        return self.repo.list_buildings(self.ctx.owner_id, property_id)

    def create_floor(self, building_id: uuid.UUID, payload: FloorCreate) -> Floor:
        building = self.repo.buildings.get_for_owner_or_404(building_id, self.ctx.owner_id, resource_name="Building")
        self._ensure_not_archived(building.property_id)
        floor = Floor(
            owner_id=self.ctx.owner_id,
            property_id=building.property_id,
            building_id=building.id,
            floor_number=payload.floor_number,
            name=payload.name.strip(),
        )
        self.db.add(floor)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Floor number already exists in this building", error_code="DUPLICATE_FLOOR") from exc
        self.db.refresh(floor)
        self.db.commit()
        return floor

    def list_floors(self, building_id: uuid.UUID) -> list[Floor]:
        self.repo.buildings.get_for_owner_or_404(building_id, self.ctx.owner_id, resource_name="Building")
        return self.repo.list_floors(self.ctx.owner_id, building_id)

    def create_room(self, floor_id: uuid.UUID, payload: RoomCreate) -> Room:
        floor = self.repo.floors.get_for_owner_or_404(floor_id, self.ctx.owner_id, resource_name="Floor")
        self._ensure_not_archived(floor.property_id)

        expected_cap = ROOM_TYPE_CAPACITY.get(payload.room_type)
        if expected_cap is not None and payload.capacity != expected_cap:
            raise ValidationAppError(
                f"{payload.room_type} room must have capacity equal to {expected_cap}",
                error_code="INVALID_ROOM_CAPACITY",
            )

        room = Room(
            owner_id=self.ctx.owner_id,
            property_id=floor.property_id,
            floor_id=floor.id,
            room_number=payload.room_number.strip(),
            room_type=payload.room_type,
            capacity=payload.capacity,
            monthly_rent=payload.monthly_rent,
            security_deposit=payload.security_deposit,
            amenities=payload.amenities,
        )
        self.db.add(room)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Room number already exists on this floor", error_code="DUPLICATE_ROOM") from exc
        self.db.refresh(room)
        self.db.commit()
        return room

    def list_property_rooms(self, property_id: uuid.UUID) -> list[Room]:
        self.repo.get_for_owner_or_404(property_id, self.ctx.owner_id, resource_name="Property")
        return self.repo.list_rooms_by_property(self.ctx.owner_id, property_id)

    def create_bed(self, room_id: uuid.UUID, payload: BedCreate) -> Bed:
        room = self.repo.rooms.get_for_owner_or_404(room_id, self.ctx.owner_id, resource_name="Room")
        self._ensure_not_archived(room.property_id)

        current_count = self.repo.count_beds_in_room(self.ctx.owner_id, room.id)
        if current_count >= room.capacity:
            raise ConflictError(
                f"Room {room.room_number} is at full capacity ({room.capacity})",
                error_code="ROOM_CAPACITY_EXCEEDED",
            )

        bed = Bed(
            owner_id=self.ctx.owner_id,
            property_id=room.property_id,
            room_id=room.id,
            bed_number=payload.bed_number.strip(),
            monthly_rent=payload.monthly_rent,
            status="AVAILABLE",
        )
        self.db.add(bed)
        try:
            self.db.flush()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Bed number already exists in this room", error_code="DUPLICATE_BED") from exc
        self.db.refresh(bed)
        self.db.commit()
        return bed

    def list_room_beds(self, room_id: uuid.UUID) -> list[Bed]:
        self.repo.rooms.get_for_owner_or_404(room_id, self.ctx.owner_id, resource_name="Room")
        return self.repo.list_beds_by_room(self.ctx.owner_id, room_id)

    def update_bed(self, bed_id: uuid.UUID, payload: BedPatch, *, ip_address: str | None = None) -> Bed:
        bed = self.repo.beds.get_for_owner_or_404(bed_id, self.ctx.owner_id, resource_name="Bed")
        self._ensure_not_archived(bed.property_id)

        if payload.monthly_rent is not None:
            bed.monthly_rent = payload.monthly_rent

        if payload.status is not None:
            if payload.status not in ("AVAILABLE", "MAINTENANCE"):
                raise ValidationAppError(
                    "Manual bed status can only be set to AVAILABLE or MAINTENANCE",
                    error_code="INVALID_BED_STATUS_TRANSITION",
                )
            if bed.status not in ("AVAILABLE", "MAINTENANCE") or self.repo.bed_has_active_or_reserved_allocation(
                self.ctx.owner_id, bed.id
            ):
                raise ConflictError(
                    "Cannot manually change status of a reserved or occupied bed",
                    error_code="BED_NOT_FREE",
                )
            old_status = bed.status
            bed.status = payload.status
            self.audit.record(
                owner_id=self.ctx.owner_id,
                actor_user_id=self.ctx.user_id,
                actor_role=self.identity.role,
                action="BED_STATUS_UPDATED",
                entity_type="beds",
                entity_id=bed.id,
                old_values={"status": old_status},
                new_values={"status": bed.status},
                ip_address=ip_address,
            )

        self.db.flush()
        self.db.refresh(bed)
        self.db.commit()
        return bed

    def get_availability(
        self,
        property_id: uuid.UUID,
        *,
        start_date: date,
        end_date: date | None = None,
        room_type: str | None = None,
        max_rent: Decimal | None = None,
    ) -> list[AvailableBedOut]:
        self.repo.get_for_owner_or_404(property_id, self.ctx.owner_id, resource_name="Property")
        if end_date is not None and end_date <= start_date:
            raise ValidationAppError("end_date must be after start_date", error_code="INVALID_DATE_RANGE")

        rows = self.repo.find_available_beds(
            self.ctx.owner_id,
            property_id,
            start_date=start_date,
            end_date=end_date,
            room_type=room_type,
            max_rent=max_rent,
        )
        return [
            AvailableBedOut(
                bed_id=bed.id,
                bed_number=bed.bed_number,
                monthly_rent=bed.monthly_rent,
                bed_status=bed.status,
                room_id=room.id,
                room_number=room.room_number,
                room_type=room.room_type,
                floor_id=floor.id,
                building_id=floor.building_id,
                property_id=bed.property_id,
                query_start_date=start_date,
                query_end_date=end_date,
            )
            for bed, room, floor in rows
        ]
