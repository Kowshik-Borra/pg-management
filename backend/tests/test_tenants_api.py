from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from tests.conftest import seed_owner_hierarchy


def test_tenant_registration_activation_pii_rules_and_isolation(
    client: TestClient,
    db_super_session: Session,
) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="ten_p4_a", slug="ten-p4-a")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="ten_p4_b", slug="ten-p4-b")

    tok_a, _ = create_access_token(
        user_id=owner_a["owner_user_id"],
        role="PG_OWNER",
        owner_id=owner_a["owner_id"],
    )
    tok_b, _ = create_access_token(
        user_id=owner_b["owner_user_id"],
        role="PG_OWNER",
        owner_id=owner_b["owner_id"],
    )
    headers_a = {"Authorization": f"Bearer {tok_a}"}
    headers_b = {"Authorization": f"Bearer {tok_b}"}

    # Full ID number (> 4 chars) is rejected by id_proof_last4 validation.
    bad_pii = client.post(
        "/api/v1/tenants",
        headers=headers_a,
        json={
            "full_name": "PII Test",
            "email": "pii@example.com",
            "phone": "+919876500001",
            "id_proof_type": "AADHAAR",
            "id_proof_last4": "123456789012",
        },
    )
    assert bad_pii.status_code == 422

    # Owner A creates tenant with last-4 metadata -> creates PENDING user + activation token.
    reg = client.post(
        "/api/v1/tenants",
        headers=headers_a,
        json={
            "full_name": "Neha Verma",
            "email": "neha@example.com",
            "phone": "+919876500002",
            "id_proof_type": "AADHAAR",
            "id_proof_last4": "4321",
        },
    )
    assert reg.status_code == 201
    t_data = reg.json()["data"]
    assert t_data["activation_required"] is True
    assert t_data["activation_token"] is not None
    tenant_id = t_data["id"]

    # Re-registering the same email under Owner A returns existing profile (never creates a duplicate).
    dup = client.post(
        "/api/v1/tenants",
        headers=headers_a,
        json={"full_name": "Neha Verma", "email": "neha@example.com", "phone": "+919876500002"},
    )
    assert dup.status_code == 201
    assert dup.json()["data"]["id"] == tenant_id

    # Tenant activates account via Phase 3 endpoint using the issued activation token.
    act = client.post(
        "/api/v1/auth/tenant/activate",
        json={"token": t_data["activation_token"], "password": "NehaPassword123!"},
    )
    assert act.status_code == 200
    tenant_tok = act.json()["data"]["access_token"]
    tenant_headers = {"Authorization": f"Bearer {tenant_tok}"}

    # Tenant can reach own stay endpoint, but gets 403 on owner tenant endpoints.
    assert client.get("/api/v1/tenants/me/stays", headers=tenant_headers).status_code == 200
    assert client.get("/api/v1/tenants", headers=tenant_headers).status_code == 403

    # Owner B gets 404 on Owner A's tenant endpoints.
    assert client.get(f"/api/v1/tenants/{tenant_id}", headers=headers_b).status_code == 404
    assert client.put(f"/api/v1/tenants/{tenant_id}", headers=headers_b, json={"full_name": "Hijack"}).status_code == 404
    assert client.get(f"/api/v1/tenants/{tenant_id}/active-stay", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/tenants/{tenant_id}/stays", headers=headers_b).status_code == 404
