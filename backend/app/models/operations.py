import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Complaint(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Maintenance or operational complaint filed by a tenant for a property."""

    __tablename__ = "complaints"
    __table_args__ = (
        CheckConstraint(
            "category IN ('PLUMBING', 'ELECTRICAL', 'CLEANING', 'FOOD', 'WIFI', 'SECURITY', 'NOISE', 'OTHER')",
            name="complaints_category",
        ),
        CheckConstraint("priority IN ('LOW', 'MEDIUM', 'HIGH', 'URGENT')", name="complaints_priority"),
        CheckConstraint(
            "status IN ('OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED', 'REOPENED')",
            name="complaints_status",
        ),
        UniqueConstraint("id", "owner_id", name="uq_complaints_id_owner"),
        ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_complaints_property",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "owner_id"],
            ["tenants.id", "tenants.owner_id"],
            name="fk_complaints_tenant",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["room_id", "owner_id", "property_id"],
            ["rooms.id", "rooms.owner_id", "rooms.property_id"],
            name="fk_complaints_room",
            ondelete="SET NULL",
        ),
        Index("ix_complaints_owner_property_status", "owner_id", "property_id", "status"),
        Index("ix_complaints_tenant_id", "tenant_id"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    room_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="MEDIUM", server_default="MEDIUM")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN", server_default="OPEN")
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    updates: Mapped[list["ComplaintUpdate"]] = relationship(
        back_populates="complaint",
        foreign_keys="ComplaintUpdate.complaint_id",
        cascade="all, delete-orphan",
    )


class ComplaintUpdate(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Immutable status-change and comment history entry for a complaint."""

    __tablename__ = "complaint_updates"
    __table_args__ = (
        CheckConstraint(
            "new_status IN ('OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED', 'REOPENED')",
            name="complaint_updates_new_status",
        ),
        ForeignKeyConstraint(
            ["complaint_id", "owner_id"],
            ["complaints.id", "complaints.owner_id"],
            name="fk_complaint_updates_complaint",
            ondelete="CASCADE",
        ),
        Index("ix_complaint_updates_complaint_id", "complaint_id", "created_at"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    complaint_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    old_status: Mapped[str | None] = mapped_column(String(20))
    new_status: Mapped[str] = mapped_column(String(20), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)

    complaint: Mapped["Complaint"] = relationship(
        back_populates="updates",
        foreign_keys=[complaint_id, owner_id],
    )


class Announcement(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Property-scoped announcement visible to the owner and resident tenants."""

    __tablename__ = "announcements"
    __table_args__ = (
        CheckConstraint("expires_at IS NULL OR expires_at > published_at", name="announcements_expiry"),
        ForeignKeyConstraint(
            ["property_id", "owner_id"],
            ["pg_properties.id", "pg_properties.owner_id"],
            name="fk_announcements_property",
            ondelete="CASCADE",
        ),
        Index("ix_announcements_owner_property_pub", "owner_id", "property_id", "published_at"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Notification(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """User-targeted notification."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_read", "user_id", "is_read", "created_at"),
        Index(
            "uq_notifications_user_event_key",
            "user_id",
            "event_key",
            unique=True,
            postgresql_where=text("event_key IS NOT NULL"),
        ),
    )

    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("owner_profiles.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    notification_type: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    event_key: Mapped[str | None] = mapped_column(String(160))
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only security and domain audit trail."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_owner_created", "owner_id", "created_at"),
        Index("ix_audit_logs_entity", "entity_type", "entity_id"),
    )

    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("owner_profiles.id", ondelete="SET NULL")
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    actor_role: Mapped[str | None] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    old_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    new_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(String(45))
