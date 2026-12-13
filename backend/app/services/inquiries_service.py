from datetime import date, datetime, timezone
import uuid

from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.core.rate_limit import rate_limiter
from app.database.rls import set_public_rls_context, set_rls_context
from app.repositories.inquiries_repository import InquiryRepository
from app.schemas.bookings import BookingCreate
from app.schemas.inquiries import (
    InquiryConvertBookingRequest,
    InquiryConvertOut,
    InquiryOut,
    InquiryStatusUpdate,
    PublicEnquiryCreate,
    PublicEnquiryOut,
)
from app.schemas.tenants import TenantCreate
from app.services.audit_service import AuditService
from app.services.bookings_service import BookingService
from app.services.isolation import require_owner_context
from app.services.tenants_service import TenantService

_TERMINAL_INQUIRY_STATUSES = {"REJECTED", "CONVERTED"}


class PublicEnquiryService:
    """Public visitor enquiry submission service executing under PUBLIC RLS with anti-spam guards."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = InquiryRepository(db)

    def submit_enquiry(
        self,
        slug: str,
        payload: PublicEnquiryCreate,
        *,
        ip_address: str | None = None,
    ) -> PublicEnquiryOut:
        if payload.website and payload.website.strip():
            raise ValidationAppError("Invalid enquiry payload", error_code="SPAM_DETECTED")

        if payload.preferred_move_in_date < date.today():
            raise ValidationAppError(
                "Preferred move-in date cannot be in the past",
                error_code="INVALID_MOVE_IN_DATE",
            )

        clean_phone = payload.visitor_phone.strip()
        rate_limiter.check(
            scope="public_enquiry_phone",
            key=f"{slug}:{clean_phone}",
            limit=2,
            window_seconds=3600,
        )

        set_public_rls_context(self.db)
        prop = self.repo.get_public_property_by_slug(slug)
        if prop is None:
            raise NotFoundError("Property listing not found", error_code="LISTING_NOT_FOUND")

        inquiry_id = self.repo.submit_public_inquiry(
            property_id=prop.id,
            visitor_name=payload.visitor_name.strip(),
            visitor_phone=clean_phone,
            visitor_email=str(payload.visitor_email).strip().lower() if payload.visitor_email else None,
            preferred_move_in_date=payload.preferred_move_in_date,
            preferred_room_type=payload.preferred_room_type,
            message=payload.message.strip() if payload.message else None,
            source_ip=ip_address,
        )
        prop_name = prop.name
        prop_slug = prop.slug
        self.db.commit()

        return PublicEnquiryOut(
            id=inquiry_id,
            property_slug=prop_slug,
            property_name=prop_name,
            status="NEW",
        )


class OwnerInquiryService:
    """PG Owner service for reviewing, updating, and converting booking enquiries."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        self.ctx = require_owner_context(identity)
        self.db = db
        self.identity = identity
        self.repo = InquiryRepository(db)
        self.audit = AuditService(db)

    def _to_out(self, inquiry, prop_name: str | None = None) -> InquiryOut:
        out = InquiryOut.model_validate(inquiry)
        out.property_name = prop_name or self.repo.get_property_name(self.ctx.owner_id, inquiry.property_id)
        return out

    def list_inquiries(
        self,
        *,
        offset: int,
        limit: int,
        property_id: uuid.UUID | None = None,
        status: str | None = None,
    ) -> tuple[list[InquiryOut], int]:
        rows, total = self.repo.list_inquiries(
            self.ctx.owner_id,
            offset=offset,
            limit=limit,
            property_id=property_id,
            status=status,
        )
        return [self._to_out(inq, pname) for inq, pname in rows], total

    def get_inquiry(self, inquiry_id: uuid.UUID) -> InquiryOut:
        inq = self.repo.get_for_owner_or_404(inquiry_id, self.ctx.owner_id, resource_name="Enquiry")
        return self._to_out(inq)

    def update_status(
        self,
        inquiry_id: uuid.UUID,
        payload: InquiryStatusUpdate,
        *,
        ip_address: str | None = None,
    ) -> InquiryOut:
        inq = self.repo.get_for_owner_or_404(inquiry_id, self.ctx.owner_id, resource_name="Enquiry")
        if inq.status in _TERMINAL_INQUIRY_STATUSES:
            raise ConflictError(
                f"Cannot modify enquiry from status '{inq.status}'",
                error_code="INVALID_INQUIRY_TRANSITION",
            )

        old_status = inq.status
        inq.status = payload.status
        if payload.owner_notes is not None:
            inq.owner_notes = payload.owner_notes.strip() or None
        inq.reviewed_by = self.ctx.user_id
        inq.reviewed_at = datetime.now(timezone.utc)

        self.audit.record(
            owner_id=self.ctx.owner_id,
            actor_user_id=self.ctx.user_id,
            actor_role=self.identity.role,
            action="INQUIRY_STATUS_UPDATED",
            entity_type="booking_inquiries",
            entity_id=inq.id,
            old_values={"status": old_status},
            new_values={"status": inq.status},
            ip_address=ip_address,
        )
        self.db.flush()
        result = self._to_out(inq)
        self.db.commit()
        return result

    def convert_to_booking(
        self,
        inquiry_id: uuid.UUID,
        payload: InquiryConvertBookingRequest,
        *,
        ip_address: str | None = None,
    ) -> InquiryConvertOut:
        inq = self.repo.get_for_owner_or_404(inquiry_id, self.ctx.owner_id, resource_name="Enquiry")
        if inq.status in _TERMINAL_INQUIRY_STATUSES:
            raise ConflictError(
                f"Cannot convert enquiry with status '{inq.status}'",
                error_code="INVALID_INQUIRY_TRANSITION",
            )

        # Preserve inquiry values before nested services commit transaction-local RLS sessions.
        inq_property_id = inq.property_id
        visitor_name = inq.visitor_name
        visitor_phone = inq.visitor_phone
        visitor_email = inq.visitor_email
        start_date = payload.requested_start_date or inq.preferred_move_in_date
        notes = payload.notes or f"Created from enquiry {inq.id}"

        tenant_out = TenantService(self.db, self.identity).create_tenant(
            TenantCreate(
                full_name=visitor_name,
                email=visitor_email,
                phone=visitor_phone,
            ),
            ip_address=ip_address,
        )

        set_rls_context(
            self.db,
            user_id=self.ctx.user_id,
            role="PG_OWNER",
            owner_id=self.ctx.owner_id,
        )
        booking_out = BookingService(self.db, self.identity).create_booking(
            BookingCreate(
                property_id=inq_property_id,
                tenant_id=tenant_out.id,
                preferred_bed_id=payload.preferred_bed_id,
                requested_start_date=start_date,
                requested_end_date=payload.requested_end_date,
                agreed_monthly_rent=payload.agreed_monthly_rent,
                agreed_deposit=payload.agreed_deposit,
                notes=notes,
            ),
            ip_address=ip_address,
        )

        set_rls_context(
            self.db,
            user_id=self.ctx.user_id,
            role="PG_OWNER",
            owner_id=self.ctx.owner_id,
        )
        inq_refreshed = self.repo.get_for_owner_or_404(
            inquiry_id, self.ctx.owner_id, resource_name="Enquiry"
        )
        inq_refreshed.status = "CONVERTED"
        inq_refreshed.converted_booking_id = booking_out.id
        inq_refreshed.reviewed_by = self.ctx.user_id
        inq_refreshed.reviewed_at = datetime.now(timezone.utc)

        self.audit.record(
            owner_id=self.ctx.owner_id,
            actor_user_id=self.ctx.user_id,
            actor_role=self.identity.role,
            action="INQUIRY_CONVERTED_TO_BOOKING",
            entity_type="booking_inquiries",
            entity_id=inq_refreshed.id,
            new_values={"booking_id": str(booking_out.id), "tenant_id": str(tenant_out.id)},
            ip_address=ip_address,
        )
        self.db.flush()
        inq_out = self._to_out(inq_refreshed)
        self.db.commit()

        return InquiryConvertOut(
            inquiry=inq_out,
            booking=booking_out,
            tenant_id=tenant_out.id,
        )
