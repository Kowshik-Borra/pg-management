from datetime import date
import uuid

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models.discovery import BookingInquiry, PropertyListing
from app.models.property import PGProperty
from app.repositories.base import OwnerScopedRepository


class InquiryRepository(OwnerScopedRepository[BookingInquiry]):
    """Data-access layer for public enquiry submission and owner enquiry review."""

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
    ) -> uuid.UUID:
        inquiry_id = self.db.scalar(
            text(
                "SELECT fn_public_submit_booking_inquiry("
                ":pid, :vname, :vphone, :vemail, :mdate, :rtype, :msg, :ip"
                ")"
            ),
            {
                "pid": property_id,
                "vname": visitor_name,
                "vphone": visitor_phone,
                "vemail": visitor_email,
                "mdate": preferred_move_in_date,
                "rtype": preferred_room_type,
                "msg": message,
                "ip": source_ip,
            },
        )
        assert inquiry_id is not None
        return inquiry_id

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
