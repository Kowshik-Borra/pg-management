from collections.abc import Callable
from dataclasses import dataclass
import uuid

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.database.connection import get_db
from app.database.rls import set_rls_context
from app.models.auth import User
from app.repositories.auth_repository import AuthRepository

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class AuthenticatedIdentity:
    """Validated identity derived strictly from JWT and live database state."""

    user_id: uuid.UUID
    role: str
    owner_id: uuid.UUID | None
    tenant_id: uuid.UUID | None
    user: User
    tenant_ids: tuple[uuid.UUID, ...] = ()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthenticatedIdentity:
    """
    Validate the Bearer JWT, enforce active user status, resolve owner/tenant scope
    from the database, and apply transaction-local PostgreSQL RLS context.
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Missing bearer token", error_code="MISSING_TOKEN")

    payload = decode_access_token(credentials.credentials)
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise UnauthorizedError("Invalid token subject", error_code="INVALID_TOKEN") from exc

    repo = AuthRepository(db)
    user = repo.get_user_by_id(user_id)
    if user is None:
        raise UnauthorizedError("User not found", error_code="INVALID_TOKEN")

    if user.status == "PENDING":
        raise ForbiddenError("Account is pending approval", error_code="ACCOUNT_PENDING")
    if user.status == "SUSPENDED" or not user.is_active:
        raise ForbiddenError("Account is suspended", error_code="ACCOUNT_SUSPENDED")

    owner_id: uuid.UUID | None = None
    tenant_id: uuid.UUID | None = None

    if user.role == "PG_OWNER":
        set_rls_context(db, user_id=user.id, role="PG_OWNER")
        profile = repo.get_owner_profile_by_user_id(user.id)
        if profile is None or profile.approval_status != "APPROVED":
            raise ForbiddenError("Owner account is not approved", error_code="OWNER_NOT_APPROVED")
        owner_id = profile.id
        set_rls_context(db, user_id=user.id, role="PG_OWNER", owner_id=owner_id)
    elif user.role == "TENANT":
        set_rls_context(db, user_id=user.id, role="TENANT")
        tenant_ids_list = repo.list_tenant_ids_by_user_id(user.id)
        tenant_ids = tuple(tenant_ids_list)
        tenant_id = tenant_ids[0] if tenant_ids else None
        set_rls_context(db, user_id=user.id, role="TENANT", tenant_id=tenant_id)
    elif user.role == "SUPER_ADMIN":
        tenant_ids = ()
        set_rls_context(db, user_id=user.id, role="SUPER_ADMIN")
    else:
        raise ForbiddenError("Unsupported account role", error_code="FORBIDDEN")

    if user.role != "TENANT":
        tenant_ids = ()

    return AuthenticatedIdentity(
        user_id=user.id,
        role=user.role,
        owner_id=owner_id,
        tenant_id=tenant_id,
        user=user,
        tenant_ids=tenant_ids,
    )


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthenticatedIdentity | None:
    """Resolve authenticated identity if Bearer token is provided; return None for anonymous callers."""
    if credentials is None:
        return None
    return get_current_user(credentials=credentials, db=db)


def require_roles(*allowed_roles: str) -> Callable[[AuthenticatedIdentity], AuthenticatedIdentity]:
    """Dependency factory restricting route access to the specified roles."""
    allowed = frozenset(allowed_roles)

    def _check_role(identity: AuthenticatedIdentity = Depends(get_current_user)) -> AuthenticatedIdentity:
        if identity.role not in allowed:
            raise ForbiddenError(
                "You do not have permission to access this resource",
                error_code="INSUFFICIENT_ROLE",
            )
        return identity

    return _check_role
