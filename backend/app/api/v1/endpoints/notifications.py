import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, get_current_user
from app.database.connection import get_db
from app.schemas.common import ApiResponse, PaginationParams
from app.schemas.notifications import (
    NotificationOut,
    NotificationReadAllOut,
    NotificationUnreadCountOut,
)
from app.services.notifications_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=ApiResponse[list[NotificationOut]])
def list_my_notifications(
    pagination: PaginationParams = Depends(),
    is_read: bool | None = Query(default=None),
    identity: AuthenticatedIdentity = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[list[NotificationOut]]:
    """List persistent in-app notifications belonging only to the authenticated user."""
    items, total = NotificationService(db, identity).list_my_notifications(
        user_id=identity.user_id,
        is_read=is_read,
        offset=pagination.offset,
        limit=pagination.page_size,
    )
    return ApiResponse(
        success=True,
        message="Notifications fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.get("/unread-count", response_model=ApiResponse[NotificationUnreadCountOut])
def unread_notification_count(
    identity: AuthenticatedIdentity = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[NotificationUnreadCountOut]:
    count = NotificationService(db, identity).get_unread_count(identity.user_id)
    return ApiResponse(
        success=True,
        message="Unread notification count fetched",
        data=NotificationUnreadCountOut(unread_count=count),
    )


@router.patch("/{notification_id}/read", response_model=ApiResponse[NotificationOut])
def mark_notification_read(
    notification_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[NotificationOut]:
    item = NotificationService(db, identity).mark_as_read(notification_id, identity.user_id)
    return ApiResponse(success=True, message="Notification marked as read", data=item)


@router.post("/read-all", response_model=ApiResponse[NotificationReadAllOut])
def mark_all_notifications_read(
    identity: AuthenticatedIdentity = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[NotificationReadAllOut]:
    updated = NotificationService(db, identity).mark_all_as_read(identity.user_id)
    return ApiResponse(
        success=True,
        message="All notifications marked as read",
        data=NotificationReadAllOut(updated_count=updated),
    )
