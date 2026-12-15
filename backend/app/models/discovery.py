import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin


class PropertyListing(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Public marketplace publishing settings and food metadata for a PG property."""

    __tablename__ = "property_listings"
    __table_args__ = (
        CheckConstraint(
            "food_availability IN ('INCLUDED', 'OPTIONAL', 'NOT_AVAILABLE')",
            name="property_listings_food_availability",
        ),
        CheckConstraint("food_monthly_charge >= 0", name="property_listings_food_charge"),
        UniqueConstraint("property_id", name="uq_property_listings_property_id"),
        ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_property_listings_property",
            ondelete="CASCADE",
        ),
        Index("ix_property_listings_owner_id", "owner_id"),
        Index("ix_property_listings_published_locality", "is_published", "locality"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tagline: Mapped[str | None] = mapped_column(String(250))
    locality: Mapped[str | None] = mapped_column(String(150))
    food_availability: Mapped[str] = mapped_column(
        String(20), nullable=False, default="NOT_AVAILABLE", server_default="NOT_AVAILABLE"
    )
    food_monthly_charge: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )


class PropertyAmenity(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Normalized searchable facility/amenity attached to a PG property."""

    __tablename__ = "property_amenities"
    __table_args__ = (
        CheckConstraint(
            "category IN ('GENERAL', 'ROOM', 'SECURITY', 'DINING', 'CONNECTIVITY', 'OTHER')",
            name="property_amenities_category",
        ),
        UniqueConstraint("property_id", "code", name="uq_property_amenities_property_code"),
        ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_property_amenities_property",
            ondelete="CASCADE",
        ),
        Index("ix_property_amenities_owner_property", "owner_id", "property_id"),
        Index("ix_property_amenities_code", "code"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(
        String(50), nullable=False, default="GENERAL", server_default="GENERAL"
    )


class FoodMenu(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Weekly food menu configuration for a PG property."""

    __tablename__ = "food_menus"
    __table_args__ = (
        UniqueConstraint("property_id", name="uq_food_menus_property_id"),
        UniqueConstraint("id", "owner_id", "property_id", name="uq_food_menus_id_owner_prop"),
        ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_food_menus_property",
            ondelete="CASCADE",
        ),
        Index("ix_food_menus_owner_id", "owner_id"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    notes: Mapped[str | None] = mapped_column(Text)

    items: Mapped[list["FoodMenuItem"]] = relationship(
        back_populates="food_menu",
        foreign_keys="FoodMenuItem.food_menu_id",
        cascade="all, delete-orphan",
    )


class FoodMenuItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Individual day and meal entry within a property's weekly food menu."""

    __tablename__ = "food_menu_items"
    __table_args__ = (
        CheckConstraint("day_of_week BETWEEN 1 AND 7", name="food_menu_items_day"),
        CheckConstraint(
            "meal_type IN ('BREAKFAST', 'LUNCH', 'SNACKS', 'DINNER')",
            name="food_menu_items_meal_type",
        ),
        CheckConstraint(
            "diet_type IN ('VEG', 'NON_VEG', 'VEG_AND_NON_VEG')",
            name="food_menu_items_diet_type",
        ),
        UniqueConstraint("food_menu_id", "day_of_week", "meal_type", name="uq_food_menu_items_slot"),
        ForeignKeyConstraint(
            ["food_menu_id", "owner_id", "property_id"],
            ["food_menus.id", "food_menus.owner_id", "food_menus.property_id"],
            name="fk_food_menu_items_menu",
            ondelete="CASCADE",
        ),
        Index("ix_food_menu_items_property_id", "property_id"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    food_menu_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    day_of_week: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    meal_type: Mapped[str] = mapped_column(String(20), nullable=False)
    item_description: Mapped[str] = mapped_column(Text, nullable=False)
    diet_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="VEG", server_default="VEG"
    )

    food_menu: Mapped["FoodMenu"] = relationship(
        back_populates="items",
        foreign_keys=[food_menu_id, owner_id, property_id],
    )


class BookingInquiry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Request-based visitor enquiry for a published PG property (non-allocating)."""

    __tablename__ = "booking_inquiries"
    __table_args__ = (
        CheckConstraint(
            "preferred_room_type IS NULL OR preferred_room_type IN ('SINGLE', 'DOUBLE', 'TRIPLE', 'SHARED')",
            name="booking_inquiries_room_type",
        ),
        CheckConstraint(
            "status IN ('NEW', 'CONTACTED', 'APPROVED', 'REJECTED', 'WITHDRAWN', 'CONVERTED')",
            name="booking_inquiries_status",
        ),
        ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_booking_inquiries_property",
            ondelete="RESTRICT",
        ),
        Index("ix_booking_inquiries_owner_status", "owner_id", "status", "created_at"),
        Index("ix_booking_inquiries_property_status", "property_id", "status"),
        Index("ix_booking_inquiries_user_created", "user_id", "created_at"),
        Index("ix_booking_inquiries_claim_token_hash", "claim_token_hash"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    visitor_name: Mapped[str] = mapped_column(String(150), nullable=False)
    visitor_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    visitor_email: Mapped[str | None] = mapped_column(String(255))
    preferred_move_in_date: Mapped[date] = mapped_column(Date, nullable=False)
    preferred_room_type: Mapped[str | None] = mapped_column(String(20))
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="NEW", server_default="NEW")
    owner_notes: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    converted_booking_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("bookings.id", ondelete="SET NULL")
    )
    source_ip: Mapped[str | None] = mapped_column(String(64))
    claim_token_hash: Mapped[str | None] = mapped_column(String(64))
    claim_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
