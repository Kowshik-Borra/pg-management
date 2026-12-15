from collections.abc import Sequence
from datetime import datetime, timezone
import uuid

from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models.operations import Complaint, ComplaintUpdate
from app.repositories.complaints_repository import ComplaintRepository
from app.schemas.complaints import (
    ComplaintCreate,
    ComplaintOut,
    ComplaintOwnerUpdate,
    ComplaintStayOptionOut,
    ComplaintUpdateOut,
)
from app.services.audit_service import AuditService
from app.services.isolation import get_optional_tenant_context, require_owner_context
from app.services.notifications_service import NotificationService

ALLOWED_COMPLAINT_TRANSITIONS: dict[str, set[str]] = {
    "OPEN": {"IN_PROGRESS"},
    "IN_PROGRESS": {"RESOLVED"},
    "RESOLVED": {"CLOSED"},
    "CLOSED": set(),
}


class ComplaintService:
    """Service layer for tenant complaint filing, owner resolution, and history tracking."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        self.db = db
        self.identity = identity
        self.repo = ComplaintRepository(db)
        self.audit = AuditService(db)
        self.notifications = NotificationService(db, identity)

    def _serialize_list(self, rows: Sequence[Complaint]) -> list[ComplaintOut]:
        prop_names, tenant_names, room_numbers, user_names = self.repo.load_display_maps(rows)
        results: list[ComplaintOut] = []
        for row in rows:
            sorted_updates = sorted(row.updates, key=lambda u: (u.created_at, str(u.id)))
            updates_out = [
                ComplaintUpdateOut(
                    id=u.id,
                    complaint_id=u.complaint_id,
                    updated_by=u.updated_by,
                    updated_by_name=user_names.get(u.updated_by) if u.updated_by else None,
                    old_status=u.old_status,
                    new_status=u.new_status,
                    comment=u.comment,
                    created_at=u.created_at,
                )
                for u in sorted_updates
            ]
            results.append(
                ComplaintOut(
                    id=row.id,
                    owner_id=row.owner_id,
                    property_id=row.property_id,
                    property_name=prop_names.get(row.property_id),
                    tenant_id=row.tenant_id,
                    tenant_name=tenant_names.get(row.tenant_id),
                    room_id=row.room_id,
                    room_number=room_numbers.get(row.room_id) if row.room_id else None,
                    category=row.category,
                    priority=row.priority,
                    title=row.title,
                    description=row.description,
                    status=row.status,
                    resolved_at=row.resolved_at,
                    created_at=row.created_at,
                    updated_at=row.updated_at,
                    updates=updates_out,
                )
            )
        return results

    def list_my_stay_options(self) -> list[ComplaintStayOptionOut]:
        ctx = get_optional_tenant_context(self.identity)
        if ctx is None:
            return []
        stays = self.repo.list_eligible_stays_for_tenant_ids(ctx.tenant_ids)
        seen_props: set[uuid.UUID] = set()
        options: list[ComplaintStayOptionOut] = []
        for alloc, prop, room in stays:
            if prop.id in seen_props:
                continue
            seen_props.add(prop.id)
            options.append(
                ComplaintStayOptionOut(
                    property_id=prop.id,
                    property_name=prop.name,
                    owner_id=prop.owner_id,
                    tenant_id=alloc.tenant_id,
                    room_id=room.id,
                    room_number=room.room_number,
                    allocation_status=alloc.status,
                )
            )
        return options

    def create_complaint_as_tenant(
        self,
        payload: ComplaintCreate,
        *,
        ip_address: str | None = None,
    ) -> ComplaintOut:
        ctx = get_optional_tenant_context(self.identity)
        if ctx is None or not ctx.tenant_ids:
            raise ForbiddenError(
                "An active or reserved stay is required to submit a complaint",
                error_code="ACTIVE_STAY_REQUIRED",
            )
        stays = self.repo.list_eligible_stays_for_tenant_ids(ctx.tenant_ids)
        if not stays:
            raise ForbiddenError(
                "An active or reserved stay is required to submit a complaint",
                error_code="ACTIVE_STAY_REQUIRED",
            )

        selected: tuple | None = None
        if payload.property_id is not None:
            for item in stays:
                if item[1].id == payload.property_id:
                    selected = item
                    break
            if selected is None:
                raise NotFoundError(
                    "Property stay not found for your account",
                    error_code="RESOURCE_NOT_FOUND",
                )
        else:
            selected = stays[0]

        alloc, prop, room = selected
        complaint = Complaint(
            owner_id=prop.owner_id,
            property_id=prop.id,
            tenant_id=alloc.tenant_id,
            room_id=room.id,
            category=payload.category,
            priority=payload.priority,
            title=payload.title.strip(),
            description=payload.description.strip(),
            status="OPEN",
        )
        self.db.add(complaint)
        self.db.flush()

        initial_update = ComplaintUpdate(
            owner_id=prop.owner_id,
            complaint_id=complaint.id,
            updated_by=ctx.user_id,
            old_status=None,
            new_status="OPEN",
            comment="Complaint submitted by resident",
        )
        self.db.add(initial_update)
        self.audit.record(
            owner_id=prop.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="COMPLAINT_CREATED",
            entity_type="complaints",
            entity_id=complaint.id,
            new_values={
                "property_id": str(prop.id),
                "category": complaint.category,
                "priority": complaint.priority,
            },
            ip_address=ip_address,
        )
        self.notifications.notify_owner(
            owner_id=prop.owner_id,
            notification_type="COMPLAINT_CREATED",
            title=f"New complaint at {prop.name}",
            message=f"{complaint.category} ({complaint.priority}): {complaint.title}",
            payload={
                "complaint_id": str(complaint.id),
                "property_id": str(prop.id),
                "priority": complaint.priority,
            },
            event_key=f"complaint:{complaint.id}:created",
        )
        self.db.commit()
        self.db.expire(complaint)
        reloaded = self.repo.get_for_tenant_ids(complaint.id, ctx.tenant_ids)
        assert reloaded is not None
        return self._serialize_list([reloaded])[0]

    def list_my_complaints(
        self,
        *,
        status: str | None = None,
        priority: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[ComplaintOut], int]:
        ctx = get_optional_tenant_context(self.identity)
        if ctx is None:
            return [], 0
        rows, total = self.repo.list_for_tenant_ids(
            tenant_ids=ctx.tenant_ids,
            status=status,
            priority=priority,
            offset=offset,
            limit=limit,
        )
        return self._serialize_list(rows), total

    def get_my_complaint(self, complaint_id: uuid.UUID) -> ComplaintOut:
        ctx = get_optional_tenant_context(self.identity)
        if ctx is None:
            raise NotFoundError("Complaint not found", error_code="RESOURCE_NOT_FOUND")
        row = self.repo.get_for_tenant_ids(complaint_id, ctx.tenant_ids)
        if row is None:
            raise NotFoundError("Complaint not found", error_code="RESOURCE_NOT_FOUND")
        return self._serialize_list([row])[0]

    def list_owner_complaints(
        self,
        *,
        property_id: uuid.UUID | None = None,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[ComplaintOut], int]:
        ctx = require_owner_context(self.identity)
        rows, total = self.repo.list_for_owner(
            owner_id=ctx.owner_id,
            property_id=property_id,
            status=status,
            priority=priority,
            category=category,
            offset=offset,
            limit=limit,
        )
        return self._serialize_list(rows), total

    def get_owner_complaint(self, complaint_id: uuid.UUID) -> ComplaintOut:
        ctx = require_owner_context(self.identity)
        row = self.repo.get_for_owner_with_updates(complaint_id, ctx.owner_id)
        if row is None:
            raise NotFoundError("Complaint not found", error_code="RESOURCE_NOT_FOUND")
        return self._serialize_list([row])[0]

    def update_owner_complaint(
        self,
        complaint_id: uuid.UUID,
        payload: ComplaintOwnerUpdate,
        *,
        ip_address: str | None = None,
    ) -> ComplaintOut:
        ctx = require_owner_context(self.identity)
        complaint = self.repo.get_for_owner_with_updates(complaint_id, ctx.owner_id)
        if complaint is None:
            raise NotFoundError("Complaint not found", error_code="RESOURCE_NOT_FOUND")

        old_status = complaint.status
        target_status = payload.status or old_status

        if target_status != old_status:
            allowed = ALLOWED_COMPLAINT_TRANSITIONS.get(old_status, set())
            if target_status not in allowed:
                raise ConflictError(
                    f"Cannot transition complaint from {old_status} to {target_status}",
                    error_code="INVALID_COMPLAINT_TRANSITION",
                )
            complaint.status = target_status
            if target_status == "RESOLVED":
                complaint.resolved_at = datetime.now(timezone.utc)

        update_row = ComplaintUpdate(
            owner_id=ctx.owner_id,
            complaint_id=complaint.id,
            updated_by=ctx.user_id,
            old_status=old_status,
            new_status=target_status,
            comment=payload.comment,
        )
        self.db.add(update_row)
        self.db.flush()

        self.audit.record(
            owner_id=ctx.owner_id,
            actor_user_id=ctx.user_id,
            actor_role=self.identity.role,
            action="COMPLAINT_UPDATED",
            entity_type="complaints",
            entity_id=complaint.id,
            old_values={"status": old_status},
            new_values={"status": target_status, "has_comment": bool(payload.comment)},
            ip_address=ip_address,
        )
        self.notifications.notify_tenant(
            tenant_id=complaint.tenant_id,
            owner_id=ctx.owner_id,
            notification_type="COMPLAINT_RESPONSE",
            title=f"Complaint updated: {complaint.title}",
            message=(
                f"Status is now {target_status}"
                + (f": {payload.comment}" if payload.comment else ".")
            ),
            payload={
                "complaint_id": str(complaint.id),
                "status": target_status,
            },
            event_key=f"complaint:{complaint.id}:update:{update_row.id}",
        )
        self.db.commit()
        self.db.expire(complaint)
        reloaded = self.repo.get_for_owner_with_updates(complaint.id, ctx.owner_id)
        assert reloaded is not None
        return self._serialize_list([reloaded])[0]
