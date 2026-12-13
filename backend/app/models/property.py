import uuid
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.auth import OwnerProfile


class PGProperty(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Top-level Paying Guest property belonging to one approved owner."""

    __tablename__ = "pg_properties"
    __table_args__ = (
        CheckConstraint("property_type IN ('MENS', 'WOMENS', 'CO_LIVING')", name="pg_properties_type"),
        CheckConstraint("status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')", name="pg_properties_status"),
        CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL)",
            name="pg_properties_lat_lng_pair",
        ),
        UniqueConstraint("id", "owner_id", name="uq_pg_properties_id_owner"),
        Index("ix_pg_properties_owner_id", "owner_id"),
        Index("ix_pg_properties_owner_status", "owner_id", "status"),
        Index("ix_pg_properties_city", "city"),
        Index("uq_pg_properties_owner_name_lower", "owner_id", text("lower(name)"), unique=True),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("owner_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(220), nullable=False, unique=True)
    property_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="CO_LIVING", server_default="CO_LIVING"
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="DRAFT", server_default="DRAFT"
    )
    description: Mapped[str | None] = mapped_column(Text)
    address_line1: Mapped[str] = mapped_column(Text, nullable=False)
    address_line2: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    pincode: Mapped[str] = mapped_column(String(15), nullable=False)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    amenities: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    house_rules: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    owner: Mapped["OwnerProfile"] = relationship(back_populates="properties")
    images: Mapped[list["PropertyImage"]] = relationship(
        back_populates="pg_property",
        cascade="all, delete-orphan",
        overlaps="buildings",
    )
    buildings: Mapped[list["Building"]] = relationship(
        back_populates="pg_property",
        cascade="all, delete-orphan",
    )


class PropertyImage(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Photo gallery entry for a PG property."""

    __tablename__ = "property_images"
    __table_args__ = (
        CheckConstraint("display_order >= 0", name="property_images_display_order"),
        ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_property_images_property",
            ondelete="CASCADE",
        ),
        Index("ix_property_images_property_id", "property_id"),
        Index(
            "uq_property_images_primary_per_property",
            "property_id",
            unique=True,
            postgresql_where=text("is_primary = true"),
        ),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    image_url: Mapped[str] = mapped_column(Text, nullable=False)
    caption: Mapped[str | None] = mapped_column(String(255))
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    pg_property: Mapped["PGProperty"] = relationship(back_populates="images")


class Building(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Building/block inside a PG property."""

    __tablename__ = "buildings"
    __table_args__ = (
        UniqueConstraint("property_id", "name", name="uq_buildings_property_name"),
        UniqueConstraint("id", "owner_id", "property_id", name="uq_buildings_id_owner_property"),
        ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_buildings_property",
            ondelete="CASCADE",
        ),
        Index("ix_buildings_owner_property", "owner_id", "property_id"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str | None] = mapped_column(String(30))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    pg_property: Mapped["PGProperty"] = relationship(back_populates="buildings")
    floors: Mapped[list["Floor"]] = relationship(back_populates="building", cascade="all, delete-orphan")


class Floor(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Floor within a building."""

    __tablename__ = "floors"
    __table_args__ = (
        UniqueConstraint("building_id", "floor_number", name="uq_floors_building_number"),
        UniqueConstraint("id", "owner_id", "property_id", name="uq_floors_id_owner_property"),
        ForeignKeyConstraint(
            ["building_id", "owner_id", "property_id"],
            ["buildings.id", "buildings.owner_id", "buildings.property_id"],
            name="fk_floors_building",
            ondelete="CASCADE",
        ),
        Index("ix_floors_building_id", "building_id"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    building_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    floor_number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)

    building: Mapped["Building"] = relationship(
        back_populates="floors",
        foreign_keys=[building_id, owner_id, property_id],
    )
    rooms: Mapped[list["Room"]] = relationship(back_populates="floor", cascade="all, delete-orphan")


class Room(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Room on a floor; room_number is unique within its floor and capacity > 0."""

    __tablename__ = "rooms"
    __table_args__ = (
        CheckConstraint(
            "room_type IN ('SINGLE', 'DOUBLE', 'TRIPLE', 'FOUR_SHARING', 'SHARED', 'DORMITORY')",
            name="rooms_type",
        ),
        CheckConstraint("capacity > 0", name="rooms_capacity_positive"),
        CheckConstraint("monthly_rent >= 0", name="rooms_monthly_rent_non_negative"),
        CheckConstraint("security_deposit >= 0", name="rooms_security_deposit_non_negative"),
        UniqueConstraint("floor_id", "room_number", name="uq_rooms_floor_room_number"),
        UniqueConstraint("id", "owner_id", "property_id", name="uq_rooms_id_owner_property"),
        ForeignKeyConstraint(
            ["floor_id", "owner_id", "property_id"],
            ["floors.id", "floors.owner_id", "floors.property_id"],
            name="fk_rooms_floor",
            ondelete="CASCADE",
        ),
        Index("ix_rooms_owner_property", "owner_id", "property_id"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    floor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    room_number: Mapped[str] = mapped_column(String(50), nullable=False)
    room_type: Mapped[str] = mapped_column(String(30), nullable=False, default="SHARED", server_default="SHARED")
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    monthly_rent: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    security_deposit: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    amenities: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    floor: Mapped["Floor"] = relationship(
        back_populates="rooms",
        foreign_keys=[floor_id, owner_id, property_id],
    )
    beds: Mapped[list["Bed"]] = relationship(back_populates="room", cascade="all, delete-orphan")


class Bed(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Individual bed inside a room; bed_number is unique within its room."""

    __tablename__ = "beds"
    __table_args__ = (
        CheckConstraint("monthly_rent >= 0", name="beds_monthly_rent_non_negative"),
        CheckConstraint("status IN ('AVAILABLE', 'RESERVED', 'OCCUPIED', 'MAINTENANCE')", name="beds_status"),
        UniqueConstraint("room_id", "bed_number", name="uq_beds_room_bed_number"),
        UniqueConstraint("id", "owner_id", "property_id", name="uq_beds_id_owner_property"),
        ForeignKeyConstraint(
            ["room_id", "owner_id", "property_id"],
            ["rooms.id", "rooms.owner_id", "rooms.property_id"],
            name="fk_beds_room",
            ondelete="CASCADE",
        ),
        Index("ix_beds_owner_property_status", "owner_id", "property_id", "status"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    room_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    bed_number: Mapped[str] = mapped_column(String(50), nullable=False)
    monthly_rent: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="AVAILABLE", server_default="AVAILABLE"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")

    room: Mapped["Room"] = relationship(
        back_populates="beds",
        foreign_keys=[room_id, owner_id, property_id],
    )
