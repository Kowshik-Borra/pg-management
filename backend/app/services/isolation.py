from dataclasses import dataclass
import uuid

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.exceptions import ForbiddenError


@dataclass(frozen=True, slots=True)
class OwnerContext:
    """Verified owner scope derived exclusively from JWT + DB identity."""

    user_id: uuid.UUID
    owner_id: uuid.UUID


@dataclass(frozen=True, slots=True)
class TenantContext:
    """Verified tenant scope derived exclusively from JWT + DB identity."""

    user_id: uuid.UUID
    tenant_id: uuid.UUID
    tenant_ids: tuple[uuid.UUID, ...] = ()


def require_owner_context(identity: AuthenticatedIdentity) -> OwnerContext:
    """Ensure the caller is an approved PG_OWNER and return their authoritative owner_id."""
    if identity.role != "PG_OWNER" or identity.owner_id is None:
        raise ForbiddenError("Owner access required", error_code="OWNER_SCOPE_REQUIRED")
    return OwnerContext(user_id=identity.user_id, owner_id=identity.owner_id)


def _resolved_tenant_ids(identity: AuthenticatedIdentity) -> tuple[uuid.UUID, ...]:
    if identity.tenant_ids:
        return identity.tenant_ids
    if identity.tenant_id is not None:
        return (identity.tenant_id,)
    return ()


def require_tenant_context(identity: AuthenticatedIdentity) -> TenantContext:
    """Ensure the caller is an active TENANT with at least one linked tenant profile."""
    tids = _resolved_tenant_ids(identity)
    if identity.role != "TENANT" or not tids:
        raise ForbiddenError("Tenant profile access required", error_code="TENANT_SCOPE_REQUIRED")
    return TenantContext(user_id=identity.user_id, tenant_id=tids[0], tenant_ids=tids)


def get_optional_tenant_context(identity: AuthenticatedIdentity) -> TenantContext | None:
    """
    Validate TENANT role and return TenantContext when one or more tenant profiles are linked,
    or None for newly self-registered tenant users who have not joined a PG yet.
    """
    if identity.role != "TENANT":
        raise ForbiddenError("Tenant access required", error_code="INSUFFICIENT_ROLE")
    tids = _resolved_tenant_ids(identity)
    if not tids:
        return None
    return TenantContext(user_id=identity.user_id, tenant_id=tids[0], tenant_ids=tids)
