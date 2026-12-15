from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import EmailDeliveryError
from app.core.rate_limit import rate_limiter
from app.core.security import create_access_token, hash_password, hash_token
from app.models import AuditLog, OwnerProfile, PasswordResetToken, Tenant, User
from app.services.auth_service import AuthService
from app.services.email_service import EmailService, email_outbox


@pytest.fixture(autouse=True)
def _reset_limiter() -> None:
    rate_limiter.reset()
    email_outbox.clear()
    yield
    rate_limiter.reset()
    email_outbox.clear()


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


def test_tenant_self_registration_session_check_and_activation_invite_isolation(
    client: TestClient,
    db_super_session: Session,
) -> None:
    from tests.conftest import seed_owner_hierarchy

    # Anonymous session probe returns 200 has_session=False without raising 401 noise.
    sess_anon = client.get("/api/v1/auth/session")
    assert sess_anon.status_code == 200
    assert sess_anon.json()["data"]["has_session"] is False

    # Tenant registers directly with email and password, receives tokens, and logs in seamlessly.
    reg_res = client.post(
        "/api/v1/auth/register-tenant",
        json={
            "email": "Direct.Tenant@Example.com",
            "password": "TenantPassword123!",
            "full_name": "Direct Tenant",
            "phone": "+919876540001",
        },
    )
    assert reg_res.status_code == 201
    reg_data = reg_res.json()["data"]
    assert reg_data["user"]["role"] == "TENANT"
    assert reg_data["user"]["status"] == "ACTIVE"
    assert reg_data["user"]["email"] == "direct.tenant@example.com"
    assert "pgc_refresh_token" in reg_res.cookies

    sess_logged_in = client.get("/api/v1/auth/session")
    assert sess_logged_in.status_code == 200
    assert sess_logged_in.json()["data"]["has_session"] is True

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "direct.tenant@example.com", "password": "TenantPassword123!"},
    )
    assert login_res.status_code == 200
    access_tok = login_res.json()["data"]["access_token"]
    assert client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_tok}"},
    ).status_code == 200

    # Owner A creates an invited PENDING tenant; public /register-tenant cannot hijack that invite.
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="inv_a", slug="inv-a")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="inv_b", slug="inv-b")
    tok_a, _ = create_access_token(
        user_id=owner_a["owner_user_id"], role="PG_OWNER", owner_id=owner_a["owner_id"]
    )
    tok_b, _ = create_access_token(
        user_id=owner_b["owner_user_id"], role="PG_OWNER", owner_id=owner_b["owner_id"]
    )

    create_t = client.post(
        "/api/v1/tenants",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={
            "full_name": "Invited Tenant",
            "email": "invited.tenant@example.com",
            "phone": "+919876540099",
        },
    )
    assert create_t.status_code == 201
    created_tenant = create_t.json()["data"]
    assert created_tenant["activation_required"] is True
    assert created_tenant["activation_path"].startswith("/activate-tenant?token=")

    hijack = client.post(
        "/api/v1/auth/register-tenant",
        json={
            "email": "invited.tenant@example.com",
            "password": "AttackerPassword123!",
            "full_name": "Hijacker",
        },
    )
    assert hijack.status_code == 409
    assert hijack.json()["error_code"] == "TENANT_INVITE_PENDING"

    # Cross-owner invite re-issue returns 404; Owner A gets a valid fresh link.
    cross_inv = client.post(
        f"/api/v1/tenants/{created_tenant['id']}/activation-invite",
        headers={"Authorization": f"Bearer {tok_b}"},
    )
    assert cross_inv.status_code == 404

    reissue = client.post(
        f"/api/v1/tenants/{created_tenant['id']}/activation-invite",
        headers={"Authorization": f"Bearer {tok_a}"},
    )
    assert reissue.status_code == 200
    assert reissue.json()["data"]["activation_token"]
    assert "/activate-tenant?token=" in reissue.json()["data"]["activation_path"]

    # Invited tenant activates using token and then logs in normally via email + password.
    act_res = client.post(
        "/api/v1/auth/tenant/activate",
        json={
            "token": reissue.json()["data"]["activation_token"],
            "password": "InvitedUserPass123!",
        },
    )
    assert act_res.status_code == 200
    assert client.post(
        "/api/v1/auth/login",
        json={"email": "invited.tenant@example.com", "password": "InvitedUserPass123!"},
    ).status_code == 200


def test_email_verification_reset_activation_delivery_and_provider_failure(
    client: TestClient,
    db_session: Session,
    db_super_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from urllib.parse import parse_qs, urlparse
    from tests.conftest import seed_owner_hierarchy

    # 1. Tenant self-registration sets is_verified=False and dispatches verification email.
    reg_res = client.post(
        "/api/v1/auth/register-tenant",
        json={
            "email": "verify.me@example.com",
            "password": "VerifyPassword123!",
            "full_name": "Verify User",
        },
    )
    assert reg_res.status_code == 201
    assert reg_res.json()["data"]["user"]["is_verified"] is False
    msgs = email_outbox.list_messages()
    assert len(msgs) == 1
    assert msgs[0].to_email == "verify.me@example.com"
    assert "verify-email?token=" in msgs[0].text_body

    # Extract raw verification token from email URL
    url_line = next(line for line in msgs[0].text_body.splitlines() if "/verify-email?token=" in line)
    token_1 = parse_qs(urlparse(url_line.strip()).query)["token"][0]

    # Invalid verification token rejected
    bad_verify = client.post("/api/v1/auth/verify-email", json={"token": "invalid-token-00000000"})
    assert bad_verify.status_code == 401
    assert bad_verify.json()["error_code"] == "INVALID_VERIFICATION_TOKEN"

    # Resend verification issues a fresh token and invalidates the previous one
    email_outbox.clear()
    resend_res = client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "verify.me@example.com"},
    )
    assert resend_res.status_code == 200
    assert len(email_outbox.list_messages()) == 1
    url_line_2 = next(
        line for line in email_outbox.list_messages()[0].text_body.splitlines() if "/verify-email?token=" in line
    )
    token_2 = parse_qs(urlparse(url_line_2.strip()).query)["token"][0]
    assert token_2 != token_1

    # Old token_1 is invalidated when token_2 was issued
    stale_verify = client.post("/api/v1/auth/verify-email", json={"token": token_1})
    assert stale_verify.status_code == 401

    # Valid token_2 verifies email
    ok_verify = client.post("/api/v1/auth/verify-email", json={"token": token_2})
    assert ok_verify.status_code == 200
    assert ok_verify.json()["data"]["is_verified"] is True

    # Reused token_2 cannot be replayed
    replay_verify = client.post("/api/v1/auth/verify-email", json={"token": token_2})
    assert replay_verify.status_code == 401

    # Expired verification token rejected
    user_row = db_session.scalar(select(User).where(User.email == "verify.me@example.com"))
    assert user_row is not None
    expired_raw = "expired_verify_tok_123456"
    now = datetime.now(timezone.utc)
    with db_session.begin_nested():
        db_session.add(
            PasswordResetToken(
                user_id=user_row.id,
                purpose="EMAIL_VERIFICATION",
                token_hash=hash_token(expired_raw),
                created_at=now - timedelta(hours=2),
                expires_at=now - timedelta(hours=1),
            )
        )
    exp_res = client.post("/api/v1/auth/verify-email", json={"token": expired_raw})
    assert exp_res.status_code == 401

    # 2. Forgot-password sends email for existing account and returns generic response for missing account.
    email_outbox.clear()
    missing_fp = client.post("/api/v1/auth/forgot-password", json={"email": "nonexistent@example.com"})
    assert missing_fp.status_code == 200
    assert len(email_outbox.list_messages()) == 0

    ok_fp = client.post("/api/v1/auth/forgot-password", json={"email": "verify.me@example.com"})
    assert ok_fp.status_code == 200
    assert len(email_outbox.list_messages()) == 1
    assert "/reset-password?token=" in email_outbox.list_messages()[0].text_body

    # 3. Owner-created tenant dispatches activation email to outbox.
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="mail_a", slug="mail-a")
    tok_a, _ = create_access_token(
        user_id=owner_a["owner_user_id"], role="PG_OWNER", owner_id=owner_a["owner_id"]
    )
    email_outbox.clear()
    ct_res = client.post(
        "/api/v1/tenants",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={
            "full_name": "Emailed Tenant",
            "email": "emailed.tenant@example.com",
            "phone": "+919876541122",
        },
    )
    assert ct_res.status_code == 201
    assert len(email_outbox.list_messages()) == 1
    assert email_outbox.list_messages()[0].to_email == "emailed.tenant@example.com"
    assert "/activate-tenant?token=" in email_outbox.list_messages()[0].text_body

    # 4. Email provider failure surfaces 503 EMAIL_DELIVERY_FAILED safely.
    def _broken_send(self: EmailService, **kwargs: object) -> None:
        raise EmailDeliveryError("SMTP upstream unavailable")

    monkeypatch.setattr(EmailService, "send", _broken_send)
    fail_fp = client.post("/api/v1/auth/forgot-password", json={"email": "verify.me@example.com"})
    assert fail_fp.status_code == 503
    assert fail_fp.json()["error_code"] == "EMAIL_DELIVERY_FAILED"
