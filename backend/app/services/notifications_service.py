from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.exceptions import NotFoundError
from app.repositories.notifications_repository import NotificationRepository
from app.schemas.notifications import NotificationOut


class NotificationService:
    """Service layer for persistent recipient-isolated in-app notifications."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity | None = None) -> None:
        self.db = db
        self.identity = identity
        self.repo = NotificationRepository(db)

    def notify_user(
        self,
        *,
        user_id: uuid.UUID,
        notification_type: str,
        title: str,
        message: str,
        owner_id: uuid.UUID | None = None,
        payload: dict[str, Any] | None = None,
        event_key: str | None = None,
    ) -> uuid.UUID | None:
        """Create an idempotent persistent notification inside the caller's active transaction."""
        return self.repo.dispatch_via_rls_safe_fn(
            owner_id=owner_id,
            user_id=user_id,
            notification_type=notification_type,
            title=title,
            message=message,
            payload=payload,
            event_key=event_key,
        )

    def notify_owner(
        self,
        *,
        owner_id: uuid.UUID,
        notification_type: str,
        title: str,
        message: str,
        payload: dict[str, Any] | None = None,
        event_key: str | None = None,
    ) -> uuid.UUID | None:
        return self.repo.dispatch_via_rls_safe_fn(
            owner_id=owner_id,
            user_id=None,
            notification_type=notification_type,
            title=title,
            message=message,
            payload=payload,
            event_key=event_key,
        )

    def notify_tenant(
        self,
        *,
        tenant_id: uuid.UUID,
        owner_id: uuid.UUID | None,
        notification_type: str,
        title: str,
        message: str,
        payload: dict[str, Any] | None = None,
        event_key: str | None = None,
    ) -> uuid.UUID | None:
        tenant_user_id = self.repo.get_tenant_user_id(tenant_id)
        if tenant_user_id is None:
            return None
        return self.notify_user(
            user_id=tenant_user_id,
            owner_id=owner_id,
            notification_type=notification_type,
            title=title,
            message=message,
            payload=payload,
            event_key=event_key,
        )

    def list_my_notifications(
        self,
        *,
        user_id: uuid.UUID,
        is_read: bool | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[NotificationOut], int]:
        rows, total = self.repo.list_for_user(
            user_id=user_id,
            is_read=is_read,
            offset=offset,
            limit=limit,
        )
        return [NotificationOut.model_validate(row) for row in rows], total

    def get_unread_count(self, user_id: uuid.UUID) -> int:
        return self.repo.count_unread_for_user(user_id)

    def mark_as_read(self, notification_id: uuid.UUID, user_id: uuid.UUID) -> NotificationOut:
        row = self.repo.get_for_user(notification_id, user_id)
        if row is None:
            raise NotFoundError("Notification not found", error_code="RESOURCE_NOT_FOUND")
        self.repo.mark_read(row)
        self.db.commit()
        self.db.refresh(row)
        return NotificationOut.model_validate(row)

    def mark_all_as_read(self, user_id: uuid.UUID) -> int:
        updated = self.repo.mark_all_read(user_id)
        self.db.commit()
        return updated
