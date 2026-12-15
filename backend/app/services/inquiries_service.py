from datetime import date, datetime, timedelta, timezone
import uuid

from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationAppError
from app.core.rate_limit import rate_limiter
from app.core.security import generate_opaque_token, hash_token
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
    UserInquiryOut,
)
from app.schemas.tenants import TenantCreate
from app.services.audit_service import AuditService
from app.services.bookings_service import BookingService
from app.services.isolation import require_owner_context
from app.services.notifications_service import NotificationService
from app.services.tenants_service import TenantService

_TERMINAL_INQUIRY_STATUSES = {"REJECTED", "WITHDRAWN", "CONVERTED"}
_OWNER_ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "NEW": {"NEW", "CONTACTED", "APPROVED", "REJECTED"},
    "CONTACTED": {"CONTACTED", "APPROVED", "REJECTED"},
    "APPROVED": {"APPROVED", "REJECTED"},
}
_USER_WITHDRAWABLE_STATUSES = {"NEW", "CONTACTED", "APPROVED"}


class PublicEnquiryService:
    """Public visitor enquiry submission service supporting both guests and authenticated users."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = InquiryRepository(db)

    def submit_enquiry(
        self,
        slug: str,
        payload: PublicEnquiryCreate,
        *,
        ip_address: str | None = None,
        user_id: uuid.UUID | None = None,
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

        raw_claim_token: str | None = None
        claim_token_hash: str | None = None
        claim_expires_at: datetime | None = None
        if user_id is None:
            raw_claim_token = generate_opaque_token()
            claim_token_hash = hash_token(raw_claim_token)
            claim_expires_at = datetime.now(timezone.utc) + timedelta(days=7)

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
            user_id=user_id,
            claim_token_hash=claim_token_hash,
            claim_expires_at=claim_expires_at,
        )
        prop_name = prop.name
        prop_slug = prop.slug
        prop_owner_id = prop.owner_id
        NotificationService(self.db).notify_owner(
            owner_id=prop_owner_id,
            notification_type="NEW_BOOKING_ENQUIRY",
            title=f"New booking enquiry for {prop_name}",
            message=f"{payload.visitor_name.strip()} enquired for move-in on {payload.preferred_move_in_date}.",
            payload={"inquiry_id": str(inquiry_id), "property_slug": prop_slug},
            event_key=f"inquiry:{inquiry_id}:created",
        )
        self.db.commit()

        return PublicEnquiryOut(
            id=inquiry_id,
            property_slug=prop_slug,
            property_name=prop_name,
            status="NEW",
            linked_to_account=user_id is not None,
            claim_token=raw_claim_token,
        )


class UserInquiryService:
    """Authenticated tenant enquiry history, guest-claim, and withdrawal service."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        if identity.role != "TENANT":
            raise ForbiddenError("Tenant access required", error_code="INSUFFICIENT_ROLE")
        self.db = db
        self.identity = identity
        self.repo = InquiryRepository(db)
        self.audit = AuditService(db)

    @staticmethod
    def _to_user_out(inq, prop, locality: str | None, image_url: str | None) -> UserInquiryOut:
        return UserInquiryOut(
            id=inq.id,
            property_id=prop.id,
            property_slug=prop.slug,
            property_name=prop.name,
            property_city=prop.city,
            property_locality=locality,
            property_image_url=image_url,
            preferred_move_in_date=inq.preferred_move_in_date,
            preferred_room_type=inq.preferred_room_type,
            message=inq.message,
            status=inq.status,
            owner_notes=inq.owner_notes,
            reviewed_at=inq.reviewed_at,
            converted_booking_id=inq.converted_booking_id,
            claimed_at=inq.claimed_at,
            created_at=inq.created_at,
            updated_at=inq.updated_at,
        )

    def _restore_user_rls(self) -> None:
        set_rls_context(
            self.db,
            user_id=self.identity.user_id,
            role=self.identity.role,
            tenant_id=self.identity.tenant_id,
        )

    def list_my_inquiries(
        self,
        *,
        offset: int,
        limit: int,
        status: str | None = None,
    ) -> tuple[list[UserInquiryOut], int]:
        rows, total = self.repo.list_user_inquiries(
            self.identity.user_id, offset=offset, limit=limit, status=status
        )
        return [self._to_user_out(inq, prop, loc, img) for inq, prop, loc, img in rows], total

    def get_my_inquiry(self, inquiry_id: uuid.UUID) -> UserInquiryOut:
        inq, prop, loc, img = self.repo.get_user_inquiry_or_404(inquiry_id, self.identity.user_id)
        return self._to_user_out(inq, prop, loc, img)

    def withdraw_my_inquiry(
        self, inquiry_id: uuid.UUID, *, ip_address: str | None = None
    ) -> UserInquiryOut:
        inq, prop, loc, img = self.repo.get_user_inquiry_or_404(inquiry_id, self.identity.user_id)
        if inq.status not in _USER_WITHDRAWABLE_STATUSES:
            raise ConflictError(
                f"Cannot withdraw enquiry with status '{inq.status}'",
                error_code="INVALID_INQUIRY_TRANSITION",
            )
        old_status = inq.status
        inq.status = "WITHDRAWN"
        self.audit.record(
            owner_id=inq.owner_id,
            actor_user_id=self.identity.user_id,
            actor_role=self.identity.role,
            action="INQUIRY_WITHDRAWN",
            entity_type="booking_inquiries",
            entity_id=inq.id,
            old_values={"status": old_status},
            new_values={"status": "WITHDRAWN"},
            ip_address=ip_address,
        )
        self.db.flush()
        result = self._to_user_out(inq, prop, loc, img)
        self.db.commit()
        return result

    def claim_guest_inquiry(
        self, claim_token: str, *, ip_address: str | None = None
    ) -> UserInquiryOut:
        token_hash = hash_token(claim_token.strip())
        inquiry_id = self.repo.claim_inquiry_by_token_hash(
            user_id=self.identity.user_id,
            token_hash=token_hash,
        )
        self._restore_user_rls()
        inq, prop, loc, img = self.repo.get_user_inquiry_or_404(inquiry_id, self.identity.user_id)
        self.audit.record(
            owner_id=inq.owner_id,
            actor_user_id=self.identity.user_id,
            actor_role=self.identity.role,
            action="INQUIRY_CLAIMED",
            entity_type="booking_inquiries",
            entity_id=inq.id,
            new_values={"user_id": str(self.identity.user_id)},
            ip_address=ip_address,
        )
        self.db.commit()
        self._restore_user_rls()
        return self._to_user_out(inq, prop, loc, img)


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
        allowed_next = _OWNER_ALLOWED_TRANSITIONS.get(inq.status, set())
        if inq.status in _TERMINAL_INQUIRY_STATUSES or payload.status not in allowed_next:
            raise ConflictError(
                f"Cannot transition enquiry from '{inq.status}' to '{payload.status}'",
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
        if inq.user_id is not None:
            NotificationService(self.db, self.identity).notify_user(
                user_id=inq.user_id,
                owner_id=self.ctx.owner_id,
                notification_type="ENQUIRY_STATUS_UPDATED",
                title=f"Enquiry updated to {inq.status}",
                message=inq.owner_notes or f"Your booking enquiry status changed to {inq.status}.",
                payload={"inquiry_id": str(inq.id), "status": inq.status},
                event_key=f"inquiry:{inq.id}:status:{inq.status}",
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
