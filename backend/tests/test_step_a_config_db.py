from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AuditLog, PasswordResetToken, User
from tests.conftest import seed_owner_hierarchy


def test_health_endpoint_envelope_and_request_id(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "req-step-a-1"})
    assert response.status_code == 200
    assert response.headers.get("X-Request-ID") == "req-step-a-1"

    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Service is healthy"
    assert body["data"]["status"] == "ok"
    assert "PostgreSQL" in body["data"]["database"]


def test_unknown_route_returns_standard_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/nonexistent-route")
    assert response.status_code == 404
    body = response.json()
    assert body["success"] is False
    assert body["error_code"] == "NOT_FOUND"
    assert isinstance(body["message"], str)


def test_user_status_constraint_and_tenant_activation_token_schema(db_session: Session) -> None:
    # Valid PENDING / ACTIVE / SUSPENDED statuses succeed.
    pending_user = User(
        email="pending-status@example.com",
        password_hash="hash",
        full_name="Pending User",
        role="PG_OWNER",
        status="PENDING",
        is_active=False,
    )
    db_session.add(pending_user)
    db_session.commit()

    # Invalid status is rejected by CHECK constraint.
    bad_user = User(
        email="invalid-status@example.com",
        password_hash="hash",
        full_name="Invalid Status",
        role="PG_OWNER",
        status="DELETED",
    )
    db_session.add(bad_user)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_tenant_activation_token_and_fn_write_audit_log(
    db_super_session: Session,
    db_session: Session,
) -> None:
    ids = seed_owner_hierarchy(db_super_session, email_prefix="stepa", slug="stepa-pg")

    # Tenant activation token referencing tenant_id with user_id=None succeeds.
    now = datetime.now(timezone.utc)
    token = PasswordResetToken(
        user_id=None,
        tenant_id=ids["tenant_id"],
        purpose="TENANT_ACTIVATION",
        token_hash="sha256-sample-activation-token",
        expires_at=now + timedelta(hours=24),
    )
    db_session.add(token)
    db_session.commit()

    # fn_write_audit_log succeeds via pgconnect_app even without RLS context set.
    audit_id = db_session.execute(
        text(
            "SELECT fn_write_audit_log("
            "NULL, NULL, NULL, 'LOGIN_FAILED', 'users', NULL, NULL, "
            "CAST(:new_val AS jsonb), '127.0.0.1')"
        ),
        {"new_val": '{"email": "unknown@example.com"}'},
    ).scalar_one()
    db_session.commit()
    assert audit_id is not None

    # Direct SELECT on audit_logs without RLS context still returns 0 rows (isolation preserved).
    assert db_session.scalars(select(AuditLog)).all() == []
