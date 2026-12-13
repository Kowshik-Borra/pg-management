import uuid

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, require_roles
from app.core.exceptions import NotFoundError
from app.core.security import create_access_token
from app.database.connection import get_db
from app.database.rls import clear_rls_context
from app.main import create_app
from app.models import PGProperty, Tenant
from app.repositories.base import OwnerScopedRepository
from app.services.isolation import require_owner_context, require_tenant_context
from tests.conftest import seed_owner_hierarchy


class _TestPropertyCreate(BaseModel):
    name: str
    slug: str
    # Malicious/spoofed owner_id supplied by client MUST be ignored.
    owner_id: uuid.UUID | None = None


def _build_isolation_test_client(db_session: Session) -> TestClient:
    app: FastAPI = create_app()

    @app.post("/api/v1/_test/properties")
    def create_prop(
        payload: _TestPropertyCreate,
        identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
        db: Session = Depends(get_db),
    ) -> dict[str, str]:
        ctx = require_owner_context(identity)
        prop = PGProperty(
            owner_id=ctx.owner_id,
            name=payload.name,
            slug=payload.slug,
            address_line1="Test Rd",
            city="Bengaluru",
            state="KA",
            pincode="560001",
        )
        db.add(prop)
        db.commit()
        return {"id": str(prop.id), "owner_id": str(prop.owner_id)}

    @app.get("/api/v1/_test/properties")
    def list_props(
        identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
        db: Session = Depends(get_db),
    ) -> dict[str, list[str]]:
        ctx = require_owner_context(identity)
        repo = OwnerScopedRepository(db, PGProperty)
        items, _total = repo.list_for_owner(ctx.owner_id)
        return {"ids": [str(p.id) for p in items]}

    @app.get("/api/v1/_test/properties/{property_id}")
    def get_prop(
        property_id: uuid.UUID,
        identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
        db: Session = Depends(get_db),
    ) -> dict[str, str]:
        ctx = require_owner_context(identity)
        repo = OwnerScopedRepository(db, PGProperty)
        prop = repo.get_for_owner_or_404(property_id, ctx.owner_id, resource_name="Property")
        return {"id": str(prop.id), "owner_id": str(prop.owner_id)}

    @app.delete("/api/v1/_test/properties/{property_id}")
    def delete_prop(
        property_id: uuid.UUID,
        identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
        db: Session = Depends(get_db),
    ) -> dict[str, bool]:
        ctx = require_owner_context(identity)
        repo = OwnerScopedRepository(db, PGProperty)
        repo.delete_for_owner_or_404(property_id, ctx.owner_id, resource_name="Property")
        db.commit()
        return {"deleted": True}

    @app.get("/api/v1/_test/tenants/{tenant_id}")
    def get_tenant_self(
        tenant_id: uuid.UUID,
        identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
        db: Session = Depends(get_db),
    ) -> dict[str, str]:
        ctx = require_tenant_context(identity)
        if tenant_id != ctx.tenant_id:
            raise NotFoundError("Tenant not found")
        tenant = db.scalar(select(Tenant).where(Tenant.id == ctx.tenant_id))
        if tenant is None:
            raise NotFoundError("Tenant not found")
        return {"id": str(tenant.id)}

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


def test_multi_owner_isolation_returns_404_and_ignores_spoofed_owner_id(
    db_super_session: Session,
    db_session: Session,
) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="iso_a", slug="iso-a")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="iso_b", slug="iso-b")

    token_a, _ = create_access_token(
        user_id=owner_a["owner_user_id"],
        role="PG_OWNER",
        owner_id=owner_a["owner_id"],
    )
    token_b, _ = create_access_token(
        user_id=owner_b["owner_user_id"],
        role="PG_OWNER",
        owner_id=owner_b["owner_id"],
    )

    tc = _build_isolation_test_client(db_session)

    # Owner B lists only Owner B's properties.
    list_b = tc.get("/api/v1/_test/properties", headers={"Authorization": f"Bearer {token_b}"})
    assert list_b.status_code == 200
    assert list_b.json()["ids"] == [str(owner_b["property_id"])]

    # Owner B attempting to GET or DELETE Owner A's property gets 404 (not 403 or 200).
    get_cross = tc.get(
        f"/api/v1/_test/properties/{owner_a['property_id']}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert get_cross.status_code == 404
    assert get_cross.json()["error_code"] == "NOT_FOUND"

    del_cross = tc.delete(
        f"/api/v1/_test/properties/{owner_a['property_id']}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert del_cross.status_code == 404

    # Even if Owner B sends Owner A's owner_id in payload, backend uses JWT owner_id (Owner B).
    create_spoof = tc.post(
        "/api/v1/_test/properties",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"name": "Owner B Extra", "slug": "owner-b-extra", "owner_id": str(owner_a["owner_id"])},
    )
    assert create_spoof.status_code == 200
    assert create_spoof.json()["owner_id"] == str(owner_b["owner_id"])

    # Owner A still sees only Owner A's property.
    list_a = tc.get("/api/v1/_test/properties", headers={"Authorization": f"Bearer {token_a}"})
    assert list_a.status_code == 200
    assert list_a.json()["ids"] == [str(owner_a["property_id"])]


def test_tenant_can_only_access_own_record(
    db_super_session: Session,
    db_session: Session,
) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="ten_iso_a", slug="ten-iso-a")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="ten_iso_b", slug="ten-iso-b")

    tenant_a_tok, _ = create_access_token(
        user_id=owner_a["tenant_user_id"],
        role="TENANT",
        tenant_id=owner_a["tenant_id"],
    )

    tc = _build_isolation_test_client(db_session)

    own_res = tc.get(
        f"/api/v1/_test/tenants/{owner_a['tenant_id']}",
        headers={"Authorization": f"Bearer {tenant_a_tok}"},
    )
    assert own_res.status_code == 200
    assert own_res.json()["id"] == str(owner_a["tenant_id"])

    cross_res = tc.get(
        f"/api/v1/_test/tenants/{owner_b['tenant_id']}",
        headers={"Authorization": f"Bearer {tenant_a_tok}"},
    )
    assert cross_res.status_code == 404
