from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.models.operations import AuditLog
from app.repositories.audit_repository import AuditRepository


class AuditService:
    """Service for recording and querying append-only audit logs."""

    def __init__(self, db: Session) -> None:
        self.repo = AuditRepository(db)

    def record(
        self,
        *,
        owner_id: uuid.UUID | None,
        actor_user_id: uuid.UUID | None,
        actor_role: str | None,
        action: str,
        entity_type: str,
        entity_id: uuid.UUID | None,
        old_values: dict[str, Any] | None = None,
        new_values: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> uuid.UUID:
        return self.repo.write_log(
            owner_id=owner_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            old_values=old_values,
            new_values=new_values,
            ip_address=ip_address,
        )

    def list_audit_logs(
        self,
        *,
        offset: int,
        limit: int,
        owner_id: uuid.UUID | None = None,
        actor_user_id: uuid.UUID | None = None,
        action: str | None = None,
        entity_type: str | None = None,
    ) -> tuple[list[AuditLog], int]:
        return self.repo.list_logs(
            offset=offset,
            limit=limit,
            owner_id=owner_id,
            actor_user_id=actor_user_id,
            action=action,
            entity_type=entity_type,
        )
