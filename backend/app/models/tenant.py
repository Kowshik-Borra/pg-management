import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.auth import OwnerProfile, User


class Tenant(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Owner-registered tenant profile; user_id may be linked after profile creation."""

    __tablename__ = "tenants"
    __table_args__ = (
        CheckConstraint("status IN ('PROSPECT', 'ACTIVE', 'FORMER', 'BLACKLISTED')", name="tenants_status"),
        CheckConstraint(
            "id_proof_last4 IS NULL OR id_proof_last4 ~ '^[A-Za-z0-9]{4}$'",
            name="tenants_id_proof_last4",
        ),
        UniqueConstraint("id", "owner_id", name="uq_tenants_id_owner"),
        UniqueConstraint("owner_id", "phone", name="uq_tenants_owner_phone"),
        UniqueConstraint("owner_id", "user_id", name="uq_tenants_owner_user_id"),
        Index("ix_tenants_owner_status", "owner_id", "status"),
        Index("ix_tenants_user_id", "user_id"),
        Index(
            "uq_tenants_owner_email_lower",
            "owner_id",
            text("lower(email)"),
            unique=True,
            postgresql_where=text("email IS NOT NULL"),
        ),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("owner_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
    )
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    emergency_contact_name: Mapped[str | None] = mapped_column(String(150))
    emergency_contact_phone: Mapped[str | None] = mapped_column(String(20))
    id_proof_type: Mapped[str | None] = mapped_column(String(50))
    id_proof_last4: Mapped[str | None] = mapped_column(String(4))
    id_proof_doc_ref: Mapped[str | None] = mapped_column(Text)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    occupation: Mapped[str | None] = mapped_column(String(120))
    permanent_address: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="PROSPECT", server_default="PROSPECT"
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )

    owner: Mapped["OwnerProfile"] = relationship(back_populates="tenants")
    user: Mapped["User | None"] = relationship(back_populates="tenant_profiles")
    bookings: Mapped[list["Booking"]] = relationship(
        back_populates="tenant",
        foreign_keys="Booking.tenant_id",
    )
    allocations: Mapped[list["BedAllocation"]] = relationship(
        back_populates="tenant",
        foreign_keys="BedAllocation.tenant_id",
    )


class Booking(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Stay booking request; does not start an Active Stay until approved & checked in."""

    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint(
            "requested_end_date IS NULL OR requested_end_date > requested_start_date",
            name="bookings_dates",
        ),
        CheckConstraint("agreed_monthly_rent >= 0", name="bookings_rent"),
        CheckConstraint("agreed_deposit >= 0", name="bookings_deposit"),
        CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'CONFIRMED', 'REJECTED', 'CANCELLED', 'EXPIRED')",
            name="bookings_status",
        ),
        UniqueConstraint("id", "owner_id", "property_id", name="uq_bookings_id_owner_property"),
        ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_bookings_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "owner_id"],
            ["tenants.id", "tenants.owner_id"],
            name="fk_bookings_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["preferred_room_id", "owner_id", "property_id"],
            ["rooms.id", "rooms.owner_id", "rooms.property_id"],
            name="fk_bookings_preferred_room",
            ondelete="SET NULL",
        ),
        ForeignKeyConstraint(
            ["preferred_bed_id", "owner_id", "property_id"],
            ["beds.id", "beds.owner_id", "beds.property_id"],
            name="fk_bookings_preferred_bed",
            ondelete="SET NULL",
        ),
        Index("ix_bookings_owner_property_status", "owner_id", "property_id", "status"),
        Index("ix_bookings_tenant_id", "tenant_id"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    preferred_room_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    preferred_bed_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    requested_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    requested_end_date: Mapped[date | None] = mapped_column(Date)
    agreed_monthly_rent: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    agreed_deposit: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="PENDING", server_default="PENDING"
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)

    tenant: Mapped["Tenant"] = relationship(
        back_populates="bookings",
        foreign_keys=[tenant_id, owner_id],
        overlaps="allocations",
    )


class BedAllocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Bed reservation/active stay record protected by a GiST date-range exclusion constraint."""

    __tablename__ = "bed_allocations"
    __table_args__ = (
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="bed_allocations_dates"),
        CheckConstraint("monthly_rent >= 0", name="bed_allocations_rent"),
        CheckConstraint(
            "status IN ('RESERVED', 'ACTIVE', 'CHECKED_OUT', 'CLOSED', 'CANCELLED')",
            name="bed_allocations_status",
        ),
        CheckConstraint(
            "status <> 'ACTIVE' OR (checked_in_at IS NOT NULL AND checked_in_by IS NOT NULL)",
            name="bed_allocations_checkin_required",
        ),
        CheckConstraint(
            "status NOT IN ('CHECKED_OUT', 'CLOSED') OR (checked_out_at IS NOT NULL AND end_date IS NOT NULL)",
            name="bed_allocations_checkout_required",
        ),
        UniqueConstraint(
            "id", "owner_id", "property_id", "tenant_id",
            name="uq_bed_allocations_id_owner_property_tenant",
        ),
        ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_bed_allocations_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "owner_id"],
            ["tenants.id", "tenants.owner_id"],
            name="fk_bed_allocations_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["bed_id", "owner_id", "property_id"],
            ["beds.id", "beds.owner_id", "beds.property_id"],
            name="fk_bed_allocations_bed",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["booking_id", "owner_id", "property_id"],
            ["bookings.id", "bookings.owner_id", "bookings.property_id"],
            name="fk_bed_allocations_booking",
            ondelete="RESTRICT",
        ),
        ExcludeConstraint(
            ("bed_id", "="),
            (text("daterange(start_date, end_date, '[)')"), "&&"),
            name="excl_bed_allocations_no_overlap",
            using="gist",
            where=text("status IN ('RESERVED', 'ACTIVE')"),
        ),
        Index("ix_bed_allocations_owner_property_status", "owner_id", "property_id", "status"),
        Index("ix_bed_allocations_tenant_id", "tenant_id"),
        Index("ix_bed_allocations_bed_id", "bed_id"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    bed_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    booking_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date)
    monthly_rent: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="RESERVED", server_default="RESERVED"
    )
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checked_in_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
    )
    checked_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checked_out_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
    )

    tenant: Mapped["Tenant"] = relationship(
        back_populates="allocations",
        foreign_keys=[tenant_id, owner_id],
        overlaps="bookings",
    )
