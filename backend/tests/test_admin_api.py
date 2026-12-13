from datetime import datetime, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.core.security import create_access_token, hash_password
from app.models import OwnerProfile, Tenant, User
from tests.conftest import seed_owner_hierarchy


@pytest.fixture(autouse=True)
def _reset_limiter() -> None:
    rate_limiter.reset()
    yield
    rate_limiter.reset()


def _create_super_admin(db_super_session: Session, email: str = "super@example.com") -> User:
    admin = User(
        email=email,
        password_hash=hash_password("SuperPass123!"),
        full_name="Root Admin",
        role="SUPER_ADMIN",
        status="ACTIVE",
        is_active=True,
        is_verified=True,
    )
    db_super_session.add(admin)
    db_super_session.commit()
    return admin


def test_admin_endpoints_enforce_super_admin_role(
    client: TestClient,
    db_super_session: Session,
) -> None:
    ids = seed_owner_hierarchy(db_super_session, email_prefix="adm_rbac", slug="adm-rbac")
    owner_tok, _ = create_access_token(
        user_id=ids["owner_user_id"],
        role="PG_OWNER",
        owner_id=ids["owner_id"],
    )
    tenant_tok, _ = create_access_token(
        user_id=ids["tenant_user_id"],
        role="TENANT",
        tenant_id=ids["tenant_id"],
    )

    endpoints = [
        ("GET", "/api/v1/admin/dashboard"),
        ("GET", "/api/v1/admin/owners"),
        ("GET", f"/api/v1/admin/owners/{ids['owner_id']}"),
        ("POST", f"/api/v1/admin/owners/{ids['owner_id']}/activate"),
        ("POST", f"/api/v1/admin/owners/{ids['owner_id']}/suspend"),
        ("GET", "/api/v1/admin/users"),
        ("GET", "/api/v1/admin/audit-logs"),
    ]

    for method, url in endpoints:
        unauth = client.request(method, url)
        assert unauth.status_code == 401

        for role_tok in (owner_tok, tenant_tok):
            forbidden = client.request(method, url, headers={"Authorization": f"Bearer {role_tok}"})
            assert forbidden.status_code == 403
            assert forbidden.json()["error_code"] == "INSUFFICIENT_ROLE"


def test_admin_owner_lifecycle_stats_users_and_audit_logs(
    client: TestClient,
    db_super_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "owner_approval_required", True)

    admin = _create_super_admin(db_super_session)
    admin_tok, _ = create_access_token(user_id=admin.id, role="SUPER_ADMIN")
    admin_headers = {"Authorization": f"Bearer {admin_tok}"}

    # Register a new PENDING owner.
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "pending_pg@example.com",
            "password": "OwnerPassword123!",
            "full_name": "Pending Owner",
            "business_name": "Pending Homes",
            "city": "Chennai",
        },
    )
    assert reg.status_code == 201
    owner_id = reg.json()["data"]["owner_id"]

    # Dashboard stats show 1 pending owner.
    dash1 = client.get("/api/v1/admin/dashboard", headers=admin_headers)
    assert dash1.status_code == 200
    assert dash1.json()["data"]["total_owners"] == 1
    assert dash1.json()["data"]["pending_owners"] == 1

    # Filter owners by approval_status=PENDING & inspect single owner.
    owners_list = client.get("/api/v1/admin/owners?approval_status=PENDING", headers=admin_headers)
    assert owners_list.status_code == 200
    assert owners_list.json()["meta"]["total_items"] == 1
    assert owners_list.json()["data"][0]["id"] == owner_id

    not_found_owner = client.get(f"/api/v1/admin/owners/{uuid.uuid4()}", headers=admin_headers)
    assert not_found_owner.status_code == 404

    # Activate the owner -> owner can now log in!
    act = client.post(f"/api/v1/admin/owners/{owner_id}/activate", headers=admin_headers)
    assert act.status_code == 200
    assert act.json()["data"]["approval_status"] == "APPROVED"
    assert act.json()["data"]["user_status"] == "ACTIVE"

    owner_login = client.post(
        "/api/v1/auth/login",
        json={"email": "pending_pg@example.com", "password": "OwnerPassword123!"},
    )
    assert owner_login.status_code == 200
    owner_access = owner_login.json()["data"]["access_token"]
    owner_refresh = owner_login.json()["data"]["refresh_token"]

    # Suspend the owner -> active refresh token revoked & access token immediately rejected.
    susp = client.post(
        f"/api/v1/admin/owners/{owner_id}/suspend",
        headers=admin_headers,
        json={"reason": "KYC verification failed"},
    )
    assert susp.status_code == 200
    assert susp.json()["data"]["approval_status"] == "SUSPENDED"
    assert susp.json()["data"]["user_status"] == "SUSPENDED"

    me_after_suspend = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {owner_access}"})
    assert me_after_suspend.status_code == 403
    assert me_after_suspend.json()["error_code"] == "ACCOUNT_SUSPENDED"

    ref_after_suspend = client.post("/api/v1/auth/refresh", json={"refresh_token": owner_refresh})
    assert ref_after_suspend.status_code == 401

    # List users with role filter.
    users_res = client.get("/api/v1/admin/users?role=PG_OWNER&status=SUSPENDED", headers=admin_headers)
    assert users_res.status_code == 200
    assert users_res.json()["meta"]["total_items"] == 1

    # Verify audit logs captured OWNER_REGISTERED, OWNER_ACTIVATED, LOGIN_SUCCESS, OWNER_SUSPENDED.
    logs_res = client.get(f"/api/v1/admin/audit-logs?owner_id={owner_id}", headers=admin_headers)
    assert logs_res.status_code == 200
    actions = {item["action"] for item in logs_res.json()["data"]}
    assert {"OWNER_REGISTERED", "OWNER_ACTIVATED", "LOGIN_SUCCESS", "OWNER_SUSPENDED"}.issubset(actions)
