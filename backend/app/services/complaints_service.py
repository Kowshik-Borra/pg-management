from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.repositories.complaints_repository import ComplaintRepository


class ComplaintService:
    """Service skeleton for tenant complaints (to be implemented in Phase 7)."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        self.db = db
        self.identity = identity
        self.repo = ComplaintRepository(db)
