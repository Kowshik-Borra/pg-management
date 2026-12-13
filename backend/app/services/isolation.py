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


def require_owner_context(identity: AuthenticatedIdentity) -> OwnerContext:
    """Ensure the caller is an approved PG_OWNER and return their authoritative owner_id."""
    if identity.role != "PG_OWNER" or identity.owner_id is None:
        raise ForbiddenError("Owner access required", error_code="OWNER_SCOPE_REQUIRED")
    return OwnerContext(user_id=identity.user_id, owner_id=identity.owner_id)


def require_tenant_context(identity: AuthenticatedIdentity) -> TenantContext:
    """Ensure the caller is an active TENANT with a linked tenant profile."""
    if identity.role != "TENANT" or identity.tenant_id is None:
        raise ForbiddenError("Tenant profile access required", error_code="TENANT_SCOPE_REQUIRED")
    return TenantContext(user_id=identity.user_id, tenant_id=identity.tenant_id)
