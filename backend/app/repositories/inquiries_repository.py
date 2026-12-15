from datetime import date, datetime
import uuid

from psycopg.errors import UniqueViolation
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.models.discovery import BookingInquiry, PropertyListing
from app.models.property import PGProperty, PropertyImage
from app.repositories.base import OwnerScopedRepository


class InquiryRepository(OwnerScopedRepository[BookingInquiry]):
    """Data-access layer for public enquiry submission, user tracking, claiming, and owner review."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, BookingInquiry)

    def get_public_property_by_slug(self, slug: str) -> PGProperty | None:
        return self.db.scalar(
            select(PGProperty)
            .join(PropertyListing, PropertyListing.property_id == PGProperty.id)
            .where(PGProperty.slug == slug, PropertyListing.is_published.is_(True))
        )

    def submit_public_inquiry(
        self,
        *,
        property_id: uuid.UUID,
        visitor_name: str,
        visitor_phone: str,
        visitor_email: str | None,
        preferred_move_in_date: date,
        preferred_room_type: str | None,
        message: str | None,
        source_ip: str | None,
        user_id: uuid.UUID | None = None,
        claim_token_hash: str | None = None,
        claim_expires_at: datetime | None = None,
    ) -> uuid.UUID:
        inquiry_id = self.db.scalar(
            text(
                "SELECT fn_public_submit_booking_inquiry("
                "CAST(:pid AS uuid), :vname, :vphone, :vemail, :mdate, :rtype, :msg, :ip, "
                "CAST(:uid AS uuid), :cthash, :cexpires"
                ")"
            ),
            {
                "pid": str(property_id),
                "vname": visitor_name,
                "vphone": visitor_phone,
                "vemail": visitor_email,
                "mdate": preferred_move_in_date,
                "rtype": preferred_room_type,
                "msg": message,
                "ip": source_ip,
                "uid": str(user_id) if user_id else None,
                "cthash": claim_token_hash,
                "cexpires": claim_expires_at,
            },
        )
        assert inquiry_id is not None
        return inquiry_id

    def claim_inquiry_by_token_hash(self, *, user_id: uuid.UUID, token_hash: str) -> uuid.UUID:
        try:
            inquiry_id = self.db.scalar(
                text("SELECT fn_claim_booking_inquiry(CAST(:uid AS uuid), :thash)"),
                {"uid": str(user_id), "thash": token_hash},
            )
            assert inquiry_id is not None
            return inquiry_id
        except IntegrityError as exc:
            self.db.rollback()
            if isinstance(getattr(exc, "orig", None), UniqueViolation):
                raise ConflictError(
                    "This booking enquiry has already been claimed",
                    error_code="INQUIRY_ALREADY_CLAIMED",
                ) from exc
            raise
        except DBAPIError as exc:
            self.db.rollback()
            sqlstate = getattr(getattr(exc, "orig", None), "sqlstate", None)
            if sqlstate == "P0002":
                raise NotFoundError(
                    "Invalid booking enquiry claim code",
                    error_code="INVALID_CLAIM_TOKEN",
                ) from exc
            if sqlstate == "P0003":
                raise ValidationAppError(
                    "This enquiry claim code has expired",
                    error_code="CLAIM_TOKEN_EXPIRED",
                ) from exc
            if sqlstate == "23505":
                raise ConflictError(
                    "This booking enquiry has already been claimed",
                    error_code="INQUIRY_ALREADY_CLAIMED",
                ) from exc
            raise

    def _primary_images_map(self, property_ids: list[uuid.UUID]) -> dict[uuid.UUID, str | None]:
        if not property_ids:
            return {}
        rows = list(
            self.db.scalars(
                select(PropertyImage)
                .where(PropertyImage.property_id.in_(property_ids))
                .order_by(PropertyImage.is_primary.desc(), PropertyImage.display_order.asc())
            ).all()
        )
        result: dict[uuid.UUID, str | None] = {}
        for img in rows:
            if img.property_id not in result:
                result[img.property_id] = img.image_url
        return result

    def list_user_inquiries(
        self,
        user_id: uuid.UUID,
        *,
        offset: int,
        limit: int,
        status: str | None = None,
    ) -> tuple[list[tuple[BookingInquiry, PGProperty, str | None, str | None]], int]:
        stmt = (
            select(BookingInquiry, PGProperty, PropertyListing.locality)
            .join(PGProperty, BookingInquiry.property_id == PGProperty.id)
            .outerjoin(PropertyListing, PropertyListing.property_id == PGProperty.id)
            .where(BookingInquiry.user_id == user_id)
        )
        if status is not None:
            stmt = stmt.where(BookingInquiry.status == status)

        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        rows = list(
            self.db.execute(
                stmt.order_by(BookingInquiry.created_at.desc()).offset(offset).limit(limit)
            ).all()
        )
        img_map = self._primary_images_map([r[1].id for r in rows])
        return [(r[0], r[1], r[2], img_map.get(r[1].id)) for r in rows], total

    def get_user_inquiry_or_404(
        self, inquiry_id: uuid.UUID, user_id: uuid.UUID
    ) -> tuple[BookingInquiry, PGProperty, str | None, str | None]:
        row = self.db.execute(
            select(BookingInquiry, PGProperty, PropertyListing.locality)
            .join(PGProperty, BookingInquiry.property_id == PGProperty.id)
            .outerjoin(PropertyListing, PropertyListing.property_id == PGProperty.id)
            .where(BookingInquiry.id == inquiry_id, BookingInquiry.user_id == user_id)
        ).first()
        if row is None:
            raise NotFoundError("Enquiry not found", error_code="ENQUIRY_NOT_FOUND")
        img_map = self._primary_images_map([row[1].id])
        return row[0], row[1], row[2], img_map.get(row[1].id)

    def list_inquiries(
        self,
        owner_id: uuid.UUID,
        *,
        offset: int,
        limit: int,
        property_id: uuid.UUID | None = None,
        status: str | None = None,
    ) -> tuple[list[tuple[BookingInquiry, str]], int]:
        stmt = (
            select(BookingInquiry, PGProperty.name)
            .join(PGProperty, BookingInquiry.property_id == PGProperty.id)
            .where(BookingInquiry.owner_id == owner_id)
        )
        if property_id is not None:
            stmt = stmt.where(BookingInquiry.property_id == property_id)
        if status is not None:
            stmt = stmt.where(BookingInquiry.status == status)

        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        rows = list(
            self.db.execute(
                stmt.order_by(BookingInquiry.created_at.desc()).offset(offset).limit(limit)
            ).all()
        )
        return [(r[0], str(r[1])) for r in rows], total

    def get_property_name(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> str | None:
        return self.db.scalar(
            select(PGProperty.name).where(
                PGProperty.owner_id == owner_id,
                PGProperty.id == property_id,
            )
        )
