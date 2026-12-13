import json
from typing import Any
import uuid

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models.operations import AuditLog


class AuditRepository:
    """Repository for writing append-only audit logs and querying audit history."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def write_log(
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
        result = self.db.execute(
            text(
                """
                SELECT fn_write_audit_log(
                    CAST(:owner_id AS uuid),
                    CAST(:actor_user_id AS uuid),
                    CAST(:actor_role AS varchar),
                    CAST(:action AS varchar),
                    CAST(:entity_type AS varchar),
                    CAST(:entity_id AS uuid),
                    CAST(:old_values AS jsonb),
                    CAST(:new_values AS jsonb),
                    CAST(:ip_address AS varchar)
                )
                """
            ),
            {
                "owner_id": str(owner_id) if owner_id else None,
                "actor_user_id": str(actor_user_id) if actor_user_id else None,
                "actor_role": actor_role,
                "action": action,
                "entity_type": entity_type,
                "entity_id": str(entity_id) if entity_id else None,
                "old_values": json.dumps(old_values) if old_values is not None else None,
                "new_values": json.dumps(new_values) if new_values is not None else None,
                "ip_address": ip_address,
            },
        ).scalar_one()
        return uuid.UUID(str(result))

    def list_logs(
        self,
        *,
        offset: int,
        limit: int,
        owner_id: uuid.UUID | None = None,
        actor_user_id: uuid.UUID | None = None,
        action: str | None = None,
        entity_type: str | None = None,
    ) -> tuple[list[AuditLog], int]:
        stmt = select(AuditLog)
        if owner_id is not None:
            stmt = stmt.where(AuditLog.owner_id == owner_id)
        if actor_user_id is not None:
            stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
        if action is not None:
            stmt = stmt.where(AuditLog.action == action)
        if entity_type is not None:
            stmt = stmt.where(AuditLog.entity_type == entity_type)

        total = int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        items = list(
            self.db.scalars(
                stmt.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)
            ).all()
        )
        return items, total
