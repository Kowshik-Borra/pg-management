from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict


class NotificationOut(BaseModel):
    """Serialized notification record returned to the recipient user."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID | None = None
    user_id: uuid.UUID
    notification_type: str
    title: str
    message: str
    payload: dict[str, Any]
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime


class NotificationUnreadCountOut(BaseModel):
    unread_count: int


class NotificationReadAllOut(BaseModel):
    updated_count: int
