from sqlalchemy.orm import Session

from app.models.operations import Notification


class NotificationRepository:
    """Notification data-access skeleton (to be expanded in Phase 7)."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.model = Notification
