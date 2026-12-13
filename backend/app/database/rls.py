import uuid
from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import text
from sqlalchemy.orm import Session


def set_rls_context(
    session: Session,
    *,
    user_id: uuid.UUID | str | None = None,
    role: str | None = None,
    owner_id: uuid.UUID | str | None = None,
    tenant_id: uuid.UUID | str | None = None,
) -> None:
    """
    Set transaction-local PostgreSQL session variables for Row-Level Security.

    Uses `set_config(..., is_local => true)` so settings automatically reset when
    the transaction commits or rolls back, preventing tenant context leakage across
    pooled connections.
    """
    session.execute(
        text(
            """
            SELECT
                set_config('app.current_user_id', :user_id, true),
                set_config('app.current_role', :role, true),
                set_config('app.current_owner_id', :owner_id, true),
                set_config('app.current_tenant_id', :tenant_id, true)
            """
        ),
        {
            "user_id": str(user_id) if user_id else "",
            "role": role or "",
            "owner_id": str(owner_id) if owner_id else "",
            "tenant_id": str(tenant_id) if tenant_id else "",
        },
    )


def clear_rls_context(session: Session) -> None:
    """Reset all transaction-local RLS session variables to empty strings."""
    set_rls_context(session)


def set_public_rls_context(session: Session) -> None:
    """Set transaction-local PostgreSQL RLS context for scoped anonymous public discovery."""
    set_rls_context(session, role="PUBLIC")


@contextmanager
def rls_transaction(
    session: Session,
    *,
    user_id: uuid.UUID | str | None = None,
    role: str | None = None,
    owner_id: uuid.UUID | str | None = None,
    tenant_id: uuid.UUID | str | None = None,
) -> Generator[Session, None, None]:
    """Run a block inside a transaction with RLS context applied."""
    with session.begin():
        set_rls_context(
            session,
            user_id=user_id,
            role=role,
            owner_id=owner_id,
            tenant_id=tenant_id,
        )
        yield session
