from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.core.security import create_access_token, hash_password, hash_token
from app.models import AuditLog, OwnerProfile, PasswordResetToken, Tenant, User
from app.services.auth_service import AuthService


@pytest.fixture(autouse=True)
def _reset_limiter() -> None:
    rate_limiter.reset()
    yield
    rate_limiter.reset()


def _create_active_user(
    db_super_session: Session,
    *,
    email: str,
    password: str,
    role: str,
    status: str = "ACTIVE",
) -> User:
    user = User(
        email=email,
        password_hash=hash_password(password),
        full_name=f"{role} User",
        role=role,
        status=status,
        is_active=(status == "ACTIVE"),
        is_verified=True,
    )
    db_super_session.add(user)
    db_super_session.commit()
    return user


def test_owner_registration_pending_and_duplicate_email(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "owner_approval_required", True)

    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "NewOwner@Example.com",
            "password": "StrongPassword123",
            "full_name": "Kiran Rao",
            "phone": "+919876543210",
            "business_name": "Kiran PG Homes",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pincode": "560001",
        },
    )
    assert res.status_code == 201
    data = res.json()["data"]
    assert data["approval_status"] == "PENDING"
    assert data["user"]["status"] == "PENDING"
    assert data["user"]["email"] == "newowner@example.com"

    # Case-insensitive duplicate email fails with 409.
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "email": "newowner@example.com",
            "password": "StrongPassword123",
            "full_name": "Duplicate Owner",
            "business_name": "Dup PG",
        },
    )
    assert dup.status_code == 409
    assert dup.json()["error_code"] == "EMAIL_ALREADY_EXISTS"


def test_owner_registration_auto_approved_and_login_me(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "owner_approval_required", False)

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "auto@example.com",
            "password": "StrongPassword123",
            "full_name": "Auto Owner",
            "business_name": "Auto Stay",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["data"]["approval_status"] == "APPROVED"

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "AUTO@example.com", "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    tokens = login.json()["data"]
    assert tokens["user"]["role"] == "PG_OWNER"
    assert tokens["user"]["owner_id"] == reg.json()["data"]["owner_id"]

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["data"]["email"] == "auto@example.com"


def test_login_rejects_pending_suspended_and_bad_password(
    client: TestClient,
    db_super_session: Session,
) -> None:
    _create_active_user(
        db_super_session,
        email="pending@example.com",
        password="Password123!",
        role="PG_OWNER",
        status="PENDING",
    )
    _create_active_user(
        db_super_session,
        email="suspended@example.com",
        password="Password123!",
        role="PG_OWNER",
        status="SUSPENDED",
    )

    pending_res = client.post(
        "/api/v1/auth/login",
        json={"email": "pending@example.com", "password": "Password123!"},
    )
    assert pending_res.status_code == 403
    assert pending_res.json()["error_code"] == "ACCOUNT_PENDING"

    suspended_res = client.post(
        "/api/v1/auth/login",
        json={"email": "suspended@example.com", "password": "Password123!"},
    )
    assert suspended_res.status_code == 403
    assert suspended_res.json()["error_code"] == "ACCOUNT_SUSPENDED"

    bad_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "suspended@example.com", "password": "WrongPassword"},
    )
    assert bad_pw.status_code == 401
    assert bad_pw.json()["error_code"] == "INVALID_CREDENTIALS"


def test_refresh_rotation_reuse_detection_and_logout(
    client: TestClient,
    db_super_session: Session,
) -> None:
    _create_active_user(
        db_super_session,
        email="admin@example.com",
        password="AdminPassword123!",
        role="SUPER_ADMIN",
        status="ACTIVE",
    )

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "AdminPassword123!"},
    )
    assert login_res.status_code == 200
    refresh_1 = login_res.json()["data"]["refresh_token"]

    # Rotate refresh_1 -> refresh_2
    ref_res = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert ref_res.status_code == 200
    refresh_2 = ref_res.json()["data"]["refresh_token"]
    assert refresh_2 != refresh_1

    # Reusing revoked refresh_1 fails AND revokes refresh_2 as a family compromise protection.
    reuse_res = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert reuse_res.status_code == 401
    assert reuse_res.json()["error_code"] == "REFRESH_TOKEN_REVOKED"

    family_revoked = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_2})
    assert family_revoked.status_code == 401

    # Fresh login + explicit logout revokes refresh token.
    login_2 = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "AdminPassword123!"},
    )
    refresh_3 = login_2.json()["data"]["refresh_token"]
    logout_res = client.post("/api/v1/auth/logout", json={"refresh_token": refresh_3})
    assert logout_res.status_code == 200

    after_logout = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_3})
    assert after_logout.status_code == 401


def test_expired_access_token_rejected_on_auth_me(
    client: TestClient,
    db_super_session: Session,
) -> None:
    admin = _create_active_user(
        db_super_session,
        email="expiry@example.com",
        password="AdminPassword123!",
        role="SUPER_ADMIN",
        status="ACTIVE",
    )
    expired_token, _ = create_access_token(
        user_id=admin.id,
        role=admin.role,
        expires_delta=timedelta(seconds=-5),
    )

    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_token}"})
    assert res.status_code == 401
    assert res.json()["error_code"] == "TOKEN_EXPIRED"


def test_forgot_and_single_use_reset_password(
    client: TestClient,
    db_super_session: Session,
    db_session: Session,
) -> None:
    user = _create_active_user(
        db_super_session,
        email="resetme@example.com",
        password="OldPassword123!",
        role="SUPER_ADMIN",
        status="ACTIVE",
    )
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "resetme@example.com", "password": "OldPassword123!"},
    )
    old_refresh = login_res.json()["data"]["refresh_token"]

    # Endpoint returns generic message without leaking account existence.
    forgot_res = client.post("/api/v1/auth/forgot-password", json={"email": "unknown@example.com"})
    assert forgot_res.status_code == 200

    # Generate reset token via AuthService and execute HTTP reset.
    raw_reset = AuthService(db_session).initiate_password_reset("resetme@example.com")
    assert raw_reset is not None

    reset_res = client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_reset, "new_password": "NewPassword456!"},
    )
    assert reset_res.status_code == 200

    # Reusing the same reset token fails.
    reuse_reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_reset, "new_password": "AnotherPassword789!"},
    )
    assert reuse_reset.status_code == 401

    # Old refresh token was revoked on password reset.
    ref_after = client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert ref_after.status_code == 401

    # New password works.
    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "resetme@example.com", "password": "NewPassword456!"},
    )
    assert new_login.status_code == 200


def test_tenant_account_activation_flow(
    client: TestClient,
    db_super_session: Session,
    db_session: Session,
) -> None:
    owner_user = _create_active_user(
        db_super_session,
        email="owner_t@example.com",
        password="OwnerPassword123!",
        role="PG_OWNER",
        status="ACTIVE",
    )
    owner = OwnerProfile(
        user_id=owner_user.id,
        business_name="Tenant Host PG",
        approval_status="APPROVED",
        approved_at=datetime.now(timezone.utc),
    )
    db_super_session.add(owner)
    db_super_session.flush()

    tenant = Tenant(
        owner_id=owner.id,
        user_id=None,
        full_name="Priya Sharma",
        email="priya@example.com",
        phone="+919800001111",
        status="ACTIVE",
    )
    db_super_session.add(tenant)
    db_super_session.commit()

    raw_activation = AuthService(db_session).create_tenant_activation_token(tenant.id)

    act_res = client.post(
        "/api/v1/auth/tenant/activate",
        json={"token": raw_activation, "password": "TenantPassword123!"},
    )
    assert act_res.status_code == 200
    pair = act_res.json()["data"]
    assert pair["user"]["role"] == "TENANT"
    assert pair["user"]["tenant_id"] == str(tenant.id)

    me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {pair['access_token']}"})
    assert me_res.status_code == 200
    assert me_res.json()["data"]["tenant_id"] == str(tenant.id)


def test_login_and_password_reset_rate_limiting(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "login_rate_limit_per_minute", 2)
    monkeypatch.setattr(settings, "password_reset_rate_limit_per_minute", 2)

    for _ in range(2):
        r = client.post("/api/v1/auth/login", json={"email": "x@example.com", "password": "bad"})
        assert r.status_code == 401
    r3 = client.post("/api/v1/auth/login", json={"email": "x@example.com", "password": "bad"})
    assert r3.status_code == 429
    assert r3.json()["error_code"] == "RATE_LIMIT_EXCEEDED"

    for _ in range(2):
        f = client.post("/api/v1/auth/forgot-password", json={"email": "x@example.com"})
        assert f.status_code == 200
    f3 = client.post("/api/v1/auth/forgot-password", json={"email": "x@example.com"})
    assert f3.status_code == 429
