from datetime import datetime, timezone
import json
from typing import Any
import uuid

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models.auth import OwnerProfile
from app.models.operations import Notification
from app.models.tenant import Tenant


class NotificationRepository:
    """Data access layer for user-scoped persistent notifications."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.model = Notification

    def dispatch_via_rls_safe_fn(
        self,
        *,
        owner_id: uuid.UUID | None,
        user_id: uuid.UUID | None,
        notification_type: str,
        title: str,
        message: str,
        payload: dict[str, Any] | None = None,
        event_key: str | None = None,
    ) -> uuid.UUID | None:
        """Insert an idempotent notification through SECURITY DEFINER helper."""
        row_id = self.db.execute(
            text(
                """
                SELECT fn_dispatch_notification(
                    CAST(:owner_id AS uuid),
                    CAST(:user_id AS uuid),
                    :notification_type,
                    :title,
                    :message,
                    CAST(:payload AS jsonb),
                    :event_key
                )
                """
            ),
            {
                "owner_id": str(owner_id) if owner_id else None,
                "user_id": str(user_id) if user_id else None,
                "notification_type": notification_type,
                "title": title[:200],
                "message": message,
                "payload": json.dumps(payload or {}),
                "event_key": event_key[:160] if event_key else None,
            },
        ).scalar_one_or_none()
        return uuid.UUID(str(row_id)) if row_id else None

    def get_owner_user_id(self, owner_id: uuid.UUID) -> uuid.UUID | None:
        return self.db.scalar(select(OwnerProfile.user_id).where(OwnerProfile.id == owner_id))

    def get_tenant_user_id(self, tenant_id: uuid.UUID) -> uuid.UUID | None:
        return self.db.scalar(select(Tenant.user_id).where(Tenant.id == tenant_id))

    def list_for_user(
        self,
        *,
        user_id: uuid.UUID,
        is_read: bool | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Notification], int]:
        stmt = select(Notification).where(Notification.user_id == user_id)
        count_stmt = select(func.count()).select_from(Notification).where(Notification.user_id == user_id)
        if is_read is not None:
            stmt = stmt.where(Notification.is_read.is_(is_read))
            count_stmt = count_stmt.where(Notification.is_read.is_(is_read))
        total = int(self.db.scalar(count_stmt) or 0)
        rows = list(
            self.db.scalars(
                stmt.order_by(Notification.created_at.desc(), Notification.id.desc())
                .offset(offset)
                .limit(limit)
            )
        )
        return rows, total

    def count_unread_for_user(self, user_id: uuid.UUID) -> int:
        return int(
            self.db.scalar(
                select(func.count())
                .select_from(Notification)
                .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            )
            or 0
        )

    def get_for_user(self, notification_id: uuid.UUID, user_id: uuid.UUID) -> Notification | None:
        return self.db.scalar(
            select(Notification).where(Notification.id == notification_id, Notification.user_id == user_id)
        )

    def mark_read(self, notification: Notification) -> Notification:
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = datetime.now(timezone.utc)
        return notification

    def mark_all_read(self, user_id: uuid.UUID) -> int:
        now = datetime.now(timezone.utc)
        rows = list(
            self.db.scalars(
                select(Notification).where(Notification.user_id == user_id, Notification.is_read.is_(False))
            )
        )
        for row in rows:
            row.is_read = True
            row.read_at = now
        return len(rows)
