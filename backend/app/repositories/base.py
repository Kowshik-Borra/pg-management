from typing import Generic, Protocol, TypeVar
import uuid

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError


class OwnerOwnedModel(Protocol):
    """Protocol for SQLAlchemy models scoped by an owner_id column."""

    id: object
    owner_id: object


class TenantOwnedModel(Protocol):
    """Protocol for SQLAlchemy models scoped by a tenant_id column."""

    id: object
    tenant_id: object


OwnerModelT = TypeVar("OwnerModelT", bound=OwnerOwnedModel)
TenantModelT = TypeVar("TenantModelT", bound=TenantOwnedModel)


class OwnerScopedRepository(Generic[OwnerModelT]):
    """
    Reusable repository base enforcing mandatory owner_id filtering on every query.
    Records belonging to another owner raise NotFoundError (HTTP 404, never 403).
    """

    def __init__(self, db: Session, model: type[OwnerModelT]) -> None:
        self.db = db
        self.model = model

    def scoped_select(self, owner_id: uuid.UUID) -> Select[tuple[OwnerModelT]]:
        """Return a SQLAlchemy Select pre-filtered by the authenticated owner_id."""
        return select(self.model).where(self.model.owner_id == owner_id)  # type: ignore[arg-type]

    def list_for_owner(
        self,
        owner_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[OwnerModelT], int]:
        base_stmt = self.scoped_select(owner_id)
        total = int(self.db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0)
        items = list(self.db.scalars(base_stmt.offset(offset).limit(limit)).all())
        return items, total

    def get_for_owner(self, record_id: uuid.UUID, owner_id: uuid.UUID) -> OwnerModelT | None:
        stmt = self.scoped_select(owner_id).where(self.model.id == record_id)  # type: ignore[arg-type]
        return self.db.scalar(stmt)

    def get_for_owner_or_404(
        self,
        record_id: uuid.UUID,
        owner_id: uuid.UUID,
        *,
        resource_name: str = "Resource",
    ) -> OwnerModelT:
        record = self.get_for_owner(record_id, owner_id)
        if record is None:
            raise NotFoundError(f"{resource_name} not found")
        return record

    def delete_for_owner_or_404(
        self,
        record_id: uuid.UUID,
        owner_id: uuid.UUID,
        *,
        resource_name: str = "Resource",
    ) -> None:
        record = self.get_for_owner_or_404(record_id, owner_id, resource_name=resource_name)
        self.db.delete(record)
        self.db.flush()


class TenantScopedRepository(Generic[TenantModelT]):
    """Reusable repository base restricting tenant queries to the authenticated tenant_id."""

    def __init__(self, db: Session, model: type[TenantModelT]) -> None:
        self.db = db
        self.model = model

    def scoped_select(self, tenant_id: uuid.UUID) -> Select[tuple[TenantModelT]]:
        return select(self.model).where(self.model.tenant_id == tenant_id)  # type: ignore[arg-type]

    def get_for_tenant_or_404(
        self,
        record_id: uuid.UUID,
        tenant_id: uuid.UUID,
        *,
        resource_name: str = "Resource",
    ) -> TenantModelT:
        stmt = self.scoped_select(tenant_id).where(self.model.id == record_id)  # type: ignore[arg-type]
        record = self.db.scalar(stmt)
        if record is None:
            raise NotFoundError(f"{resource_name} not found")
        return record
