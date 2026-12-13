from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.repositories.notifications_repository import NotificationRepository


class NotificationService:
    """Service skeleton for user notifications (to be implemented in Phase 7)."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        self.db = db
        self.identity = identity
        self.repo = NotificationRepository(db)
