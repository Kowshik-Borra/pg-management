from datetime import date, datetime, timezone
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.exceptions import ConflictError, ValidationAppError
from app.models.property import Bed, PGProperty, Room
from app.models.tenant import BedAllocation, Booking, Tenant
from app.repositories.base import OwnerScopedRepository
from app.repositories.bookings_repository import BookingRepository
from app.schemas.bookings import (
    AllocationCheckOutRequest,
    AllocationOut,
    BookingApproveOut,
    BookingApproveRequest,
    BookingCreate,
    BookingOut,
)
from app.services.audit_service import AuditService
from app.services.isolation import get_optional_tenant_context, require_owner_context
from app.services.notifications_service import NotificationService


class BookingService:
    """Business rules and 2-layer concurrency control for bookings and bed allocations."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        self.db = db
        self.identity = identity
        self.repo = BookingRepository(db)
        self.properties = OwnerScopedRepository(db, PGProperty)
        self.tenants = OwnerScopedRepository(db, Tenant)
        self.rooms = OwnerScopedRepository(db, Room)
        self.beds = OwnerScopedRepository(db, Bed)
        self.audit = AuditService(db)
        self.notifications = NotificationService(db, identity)

    def create_booking(self, payload: BookingCreate, *, ip_address: str | None = None) -> BookingOut:
        ctx = require_owner_context(self.identity)
        prop = self.properties.get_for_owner_or_404(payload.property_id, ctx.owner_id, resource_name="Property")
        if prop.status != "ACTIVE":
            raise ConflictError("Bookings can only be created for ACTIVE properties", error_code="PROPERTY_NOT_ACTIVE")

        self.tenants.get_for_owner_or_404(payload.tenant_id, ctx.owner_id, resource_name="Tenant")

        if payload.preferred_room_id is not None:
            room = self.rooms.get_for_owner_or_404(payload.preferred_room_id, ctx.owner_id, resource_name="Room")
            if room.property_id != prop.id:
                raise ValidationAppError("Room does not belong to the selected property", error_code="ROOM_PROPERTY_MISMATCH")

        if payload.preferred_bed_id is not None:
            bed = self.beds.get_for_owner_or_404(payload.preferred_bed_id, ctx.owner_id, resource_name="Bed")
            if bed.property_id != prop.id:
                raise ValidationAppError("Bed does not belong to the selected property", error_code="BED_PROPERTY_MISMATCH")
            if bed.status == "MAINTENANCE" or not bed.is_active:
                raise ConflictError("Selected bed is under maintenance or inactive", error_code="BED_UNAVAILABLE")
            if self.repo.has_overlapping_allocation(
                bed_id=bed.id,
                start_date=payload.requested_start_date,
                end_date=payload.requested_end_date,
            ):
                raise ConflictError(
                    "Selected bed already has an overlapping reservation or active stay",
                    error_code="BED_OVERLAP_CONFLICT",
                )

        booking = Booking(
            owner_id=ctx.owner_id,
            property_id=prop.id,
            tenant_id=payload.tenant_id,
            preferred_room_id=payload.preferred_room_id,
            preferred_bed_id=payload.preferred_bed_id,
            requested_start_date=payload.requested_start_date,
            requested_end_date=payload.requested_end_date,
            agreed_monthly_rent=payload.agreed_monthly_rent,
            agreed_deposit=payload.agreed_deposit,
            status="PENDING",
            notes=payload.notes,
        )
        self.db.add(booking)
        self.db.flush()
        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="BOOKING_CREATED",
            entity_type="bookings",
            entity_id=booking.id,
            new_values={"status": "PENDING", "property_id": str(prop.id)},
            ip_address=ip_address,
        )
        self.db.flush()
        self.db.refresh(booking)
        self.db.commit()
        return BookingOut.model_validate(booking)

    def list_bookings(
        self,
        *,
        offset: int,
        limit: int,
        property_id: uuid.UUID | None = None,
        status: str | None = None,
    ) -> tuple[list[BookingOut], int]:
        ctx = require_owner_context(self.identity)
        items, total = self.repo.list_bookings(
            ctx.owner_id,
            offset=offset,
            limit=limit,
            property_id=property_id,
            status=status,
        )
        return [BookingOut.model_validate(b) for b in items], total

    def list_my_bookings_as_tenant(self) -> list[BookingOut]:
        ctx = get_optional_tenant_context(self.identity)
        if ctx is None:
            return []
        items = self.repo.list_bookings_for_tenant(ctx.tenant_ids)
        return [BookingOut.model_validate(b) for b in items]

    def approve_booking(
        self,
        booking_id: uuid.UUID,
        payload: BookingApproveRequest | None = None,
        *,
        ip_address: str | None = None,
    ) -> BookingApproveOut:
        ctx = require_owner_context(self.identity)
        booking = self.repo.get_for_owner_or_404(booking_id, ctx.owner_id, resource_name="Booking")

        if booking.status != "PENDING":
            raise ConflictError(
                f"Only PENDING bookings can be approved (current status: {booking.status})",
                error_code="INVALID_BOOKING_TRANSITION",
            )

        target_bed_id = (payload.bed_id if payload and payload.bed_id else None) or booking.preferred_bed_id
        if target_bed_id is None:
            raise ValidationAppError("A bed_id must be specified to approve a booking", error_code="BED_REQUIRED")

        # Layer 1 Concurrency: lock the bed row FOR UPDATE before overlap check & allocation write.
        bed = self.repo.get_bed_for_update_or_404(target_bed_id, ctx.owner_id)
        if bed.property_id != booking.property_id:
            raise ValidationAppError("Bed does not belong to booking property", error_code="BED_PROPERTY_MISMATCH")
        if not bed.is_active or bed.status == "MAINTENANCE":
            raise ConflictError("Bed is unavailable for reservation", error_code="BED_UNAVAILABLE")

        if self.repo.has_overlapping_allocation(
            bed_id=bed.id,
            start_date=booking.requested_start_date,
            end_date=booking.requested_end_date,
        ):
            raise ConflictError(
                "Bed already has an overlapping reservation or active allocation",
                error_code="BED_OVERLAP_CONFLICT",
            )

        now = datetime.now(timezone.utc)
        booking.status = "CONFIRMED"
        booking.reviewed_by = ctx.user_id
        booking.reviewed_at = now
        booking.preferred_bed_id = bed.id
        booking.preferred_room_id = bed.room_id

        # Approval creates a RESERVED allocation (NOT Active Stay) and marks bed RESERVED.
        if bed.status == "AVAILABLE":
            bed.status = "RESERVED"
        self.db.flush()

        allocation = BedAllocation(
            owner_id=ctx.owner_id,
            property_id=booking.property_id,
            tenant_id=booking.tenant_id,
            bed_id=bed.id,
            booking_id=booking.id,
            start_date=booking.requested_start_date,
            end_date=booking.requested_end_date,
            monthly_rent=booking.agreed_monthly_rent,
            status="RESERVED",
        )
        self.db.add(allocation)
        try:
            self.db.flush()
        except IntegrityError as exc:
            # Layer 2 Concurrency: PostgreSQL GiST exclusion constraint prevents overlapping allocations.
            self.db.rollback()
            raise ConflictError(
                "Bed already has an overlapping reservation or active allocation",
                error_code="BED_OVERLAP_CONFLICT",
            ) from exc

        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="BOOKING_APPROVED",
            entity_type="bookings",
            entity_id=booking.id,
            old_values={"status": "PENDING"},
            new_values={"status": "CONFIRMED", "allocation_id": str(allocation.id), "bed_id": str(bed.id)},
            ip_address=ip_address,
        )
        self.notifications.notify_tenant(
            tenant_id=booking.tenant_id,
            owner_id=ctx.owner_id,
            notification_type="RESERVATION_CONFIRMED",
            title="Reservation confirmed",
            message=f"Bed {bed.bed_number} has been reserved starting {allocation.start_date}.",
            payload={"booking_id": str(booking.id), "allocation_id": str(allocation.id)},
            event_key=f"booking:{booking.id}:confirmed",
        )
        self.db.flush()
        self.db.refresh(booking)
        self.db.refresh(allocation)
        self.db.commit()
        return BookingApproveOut(
            booking=BookingOut.model_validate(booking),
            allocation=AllocationOut.model_validate(allocation),
        )

    def cancel_booking(
        self,
        booking_id: uuid.UUID,
        *,
        reason: str | None = None,
        ip_address: str | None = None,
    ) -> BookingOut:
        ctx = require_owner_context(self.identity)
        booking = self.repo.get_for_owner_or_404(booking_id, ctx.owner_id, resource_name="Booking")

        if booking.status not in ("PENDING", "CONFIRMED", "APPROVED"):
            raise ConflictError(
                f"Cannot cancel booking in status {booking.status}",
                error_code="INVALID_BOOKING_TRANSITION",
            )

        old_status = booking.status
        if booking.status in ("CONFIRMED", "APPROVED"):
            alloc = self.repo.get_allocation_by_booking_id(booking.id, ctx.owner_id)
            if alloc is not None:
                if alloc.status != "RESERVED":
                    raise ConflictError(
                        "Cannot cancel booking after check-in; use check-out instead",
                        error_code="CANNOT_CANCEL_AFTER_CHECKIN",
                    )
                bed = self.repo.get_bed_for_update_or_404(alloc.bed_id, ctx.owner_id)
                alloc.status = "CANCELLED"
                if not self.repo.has_other_active_or_reserved_allocations(
                    bed_id=bed.id,
                    exclude_allocation_id=alloc.id,
                ):
                    bed.status = "AVAILABLE"

        booking.status = "CANCELLED"
        if reason:
            booking.notes = f"{booking.notes}\nCancelled: {reason}".strip() if booking.notes else f"Cancelled: {reason}"

        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="BOOKING_CANCELLED",
            entity_type="bookings",
            entity_id=booking.id,
            old_values={"status": old_status},
            new_values={"status": "CANCELLED", "reason": reason},
            ip_address=ip_address,
        )
        self.db.flush()
        self.db.refresh(booking)
        self.db.commit()
        return BookingOut.model_validate(booking)

    def list_allocations(
        self,
        *,
        offset: int,
        limit: int,
        property_id: uuid.UUID | None = None,
        status: str | None = None,
    ) -> tuple[list[AllocationOut], int]:
        ctx = require_owner_context(self.identity)
        items, total = self.repo.list_allocations(
            ctx.owner_id,
            offset=offset,
            limit=limit,
            property_id=property_id,
            status=status,
        )
        return [AllocationOut.model_validate(a) for a in items], total

    def check_in(self, allocation_id: uuid.UUID, *, ip_address: str | None = None) -> AllocationOut:
        ctx = require_owner_context(self.identity)
        alloc = self.repo.get_allocation_for_update_or_404(allocation_id, ctx.owner_id)
        if alloc.status != "RESERVED":
            raise ConflictError(
                f"Only RESERVED allocations can check in (current status: {alloc.status})",
                error_code="INVALID_ALLOCATION_TRANSITION",
            )

        bed = self.repo.get_bed_for_update_or_404(alloc.bed_id, ctx.owner_id)
        tenant = self.tenants.get_for_owner_or_404(alloc.tenant_id, ctx.owner_id, resource_name="Tenant")

        alloc.status = "ACTIVE"
        alloc.checked_in_at = datetime.now(timezone.utc)
        alloc.checked_in_by = ctx.user_id
        bed.status = "OCCUPIED"
        tenant.status = "ACTIVE"

        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="ALLOCATION_CHECKED_IN",
            entity_type="bed_allocations",
            entity_id=alloc.id,
            old_values={"status": "RESERVED"},
            new_values={"status": "ACTIVE", "bed_id": str(bed.id)},
            ip_address=ip_address,
        )
        self.db.flush()
        self.db.refresh(alloc)
        self.db.commit()
        return AllocationOut.model_validate(alloc)

    def check_out(
        self,
        allocation_id: uuid.UUID,
        payload: AllocationCheckOutRequest | None = None,
        *,
        ip_address: str | None = None,
    ) -> AllocationOut:
        ctx = require_owner_context(self.identity)
        alloc = self.repo.get_allocation_for_update_or_404(allocation_id, ctx.owner_id)
        if alloc.status != "ACTIVE":
            raise ConflictError(
                f"Only ACTIVE allocations can check out (current status: {alloc.status})",
                error_code="INVALID_ALLOCATION_TRANSITION",
            )

        req = payload or AllocationCheckOutRequest()
        checkout_date = req.end_date or max(date.today(), alloc.start_date)
        if checkout_date < alloc.start_date:
            raise ValidationAppError(
                "Check-out end_date cannot be earlier than start_date",
                error_code="INVALID_CHECKOUT_DATE",
            )

        bed = self.repo.get_bed_for_update_or_404(alloc.bed_id, ctx.owner_id)

        alloc.status = "CLOSED"
        alloc.end_date = checkout_date
        alloc.checked_out_at = datetime.now(timezone.utc)
        alloc.checked_out_by = ctx.user_id

        if not self.repo.has_other_active_or_reserved_allocations(
            bed_id=bed.id,
            exclude_allocation_id=alloc.id,
        ):
            bed.status = req.bed_status

        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="ALLOCATION_CHECKED_OUT",
            entity_type="bed_allocations",
            entity_id=alloc.id,
            old_values={"status": "ACTIVE"},
            new_values={
                "status": "CLOSED",
                "end_date": str(checkout_date),
                "bed_status": bed.status,
            },
            ip_address=ip_address,
        )
        self.db.flush()
        self.db.refresh(alloc)
        self.db.commit()
        return AllocationOut.model_validate(alloc)
