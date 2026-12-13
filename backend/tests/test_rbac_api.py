from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, get_current_user, require_roles
from app.core.security import create_access_token, hash_password
from app.database.connection import get_db
from app.database.rls import clear_rls_context
from app.main import create_app
from app.models import OwnerProfile, Tenant, User


def _build_rbac_test_client(db_session: Session) -> TestClient:
    app: FastAPI = create_app()

    @app.get("/api/v1/_test/protected")
    def protected_any(identity: AuthenticatedIdentity = Depends(get_current_user)) -> dict[str, str]:
        return {"role": identity.role}

    @app.get("/api/v1/_test/owner-only")
    def owner_only(identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER"))) -> dict[str, str]:
        return {"owner_id": str(identity.owner_id)}

    @app.get("/api/v1/_test/admin-only")
    def admin_only(identity: AuthenticatedIdentity = Depends(require_roles("SUPER_ADMIN"))) -> dict[str, str]:
        return {"user_id": str(identity.user_id)}

    @app.get("/api/v1/_test/tenant-only")
    def tenant_only(identity: AuthenticatedIdentity = Depends(require_roles("TENANT"))) -> dict[str, str]:
        return {"tenant_id": str(identity.tenant_id)}

    def _override_get_db():
        try:
            yield db_session
        finally:
            try:
                clear_rls_context(db_session)
            except Exception:
                db_session.rollback()

    app.dependency_overrides[get_db] = _override_get_db
    return TestClient(app)


def test_rbac_rejects_missing_invalid_expired_and_suspended_users(
    db_super_session: Session,
    db_session: Session,
) -> None:
    user = User(
        email="rbac_owner@example.com",
        password_hash=hash_password("Pass1234!"),
        full_name="RBAC Owner",
        role="PG_OWNER",
        status="ACTIVE",
        is_active=True,
    )
    db_super_session.add(user)
    db_super_session.flush()
    owner = OwnerProfile(
        user_id=user.id,
        business_name="RBAC Stay",
        approval_status="APPROVED",
        approved_at=datetime.now(timezone.utc),
    )
    db_super_session.add(owner)
    db_super_session.commit()

    tc = _build_rbac_test_client(db_session)

    # Missing token -> 401
    assert tc.get("/api/v1/_test/protected").status_code == 401

    # Invalid token -> 401
    assert tc.get("/api/v1/_test/protected", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401

    # Expired token -> 401
    expired, _ = create_access_token(
        user_id=user.id,
        role="PG_OWNER",
        owner_id=owner.id,
        expires_delta=timedelta(seconds=-10),
    )
    exp_res = tc.get("/api/v1/_test/protected", headers={"Authorization": f"Bearer {expired}"})
    assert exp_res.status_code == 401
    assert exp_res.json()["error_code"] == "TOKEN_EXPIRED"

    # Valid token works while ACTIVE
    valid, _ = create_access_token(user_id=user.id, role="PG_OWNER", owner_id=owner.id)
    assert tc.get("/api/v1/_test/protected", headers={"Authorization": f"Bearer {valid}"}).status_code == 200

    # Suspending the user immediately rejects even an unexpired JWT!
    user.status = "SUSPENDED"
    user.is_active = False
    db_super_session.commit()

    susp_res = tc.get("/api/v1/_test/protected", headers={"Authorization": f"Bearer {valid}"})
    assert susp_res.status_code == 403
    assert susp_res.json()["error_code"] == "ACCOUNT_SUSPENDED"


def test_rbac_role_enforcement_across_all_three_roles(
    db_super_session: Session,
    db_session: Session,
) -> None:
    admin = User(email="r_admin@example.com", password_hash="h", full_name="Admin", role="SUPER_ADMIN", status="ACTIVE")
    owner_u = User(email="r_owner@example.com", password_hash="h", full_name="Owner", role="PG_OWNER", status="ACTIVE")
    tenant_u = User(email="r_tenant@example.com", password_hash="h", full_name="Tenant", role="TENANT", status="ACTIVE")
    db_super_session.add_all([admin, owner_u, tenant_u])
    db_super_session.flush()

    owner = OwnerProfile(
        user_id=owner_u.id,
        business_name="Role PG",
        approval_status="APPROVED",
        approved_at=datetime.now(timezone.utc),
    )
    db_super_session.add(owner)
    db_super_session.flush()

    tenant = Tenant(
        owner_id=owner.id,
        user_id=tenant_u.id,
        full_name="Tenant R",
        phone="+919876540000",
        status="ACTIVE",
    )
    db_super_session.add(tenant)
    db_super_session.commit()

    admin_tok, _ = create_access_token(user_id=admin.id, role="SUPER_ADMIN")
    owner_tok, _ = create_access_token(user_id=owner_u.id, role="PG_OWNER", owner_id=owner.id)
    tenant_tok, _ = create_access_token(user_id=tenant_u.id, role="TENANT", tenant_id=tenant.id)

    tc = _build_rbac_test_client(db_session)

    assert tc.get("/api/v1/_test/admin-only", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 200
    assert tc.get("/api/v1/_test/admin-only", headers={"Authorization": f"Bearer {owner_tok}"}).status_code == 403
    assert tc.get("/api/v1/_test/admin-only", headers={"Authorization": f"Bearer {tenant_tok}"}).status_code == 403

    assert tc.get("/api/v1/_test/owner-only", headers={"Authorization": f"Bearer {owner_tok}"}).status_code == 200
    assert tc.get("/api/v1/_test/owner-only", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 403
    assert tc.get("/api/v1/_test/owner-only", headers={"Authorization": f"Bearer {tenant_tok}"}).status_code == 403

    assert tc.get("/api/v1/_test/tenant-only", headers={"Authorization": f"Bearer {tenant_tok}"}).status_code == 200
    assert tc.get("/api/v1/_test/tenant-only", headers={"Authorization": f"Bearer {owner_tok}"}).status_code == 403
    assert tc.get("/api/v1/_test/tenant-only", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 403
