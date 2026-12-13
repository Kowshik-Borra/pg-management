from sqlalchemy.orm import Session

from app.models.operations import Complaint
from app.repositories.base import OwnerScopedRepository


class ComplaintRepository(OwnerScopedRepository[Complaint]):
    """Complaint data-access skeleton (to be expanded in Phase 7)."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Complaint)
