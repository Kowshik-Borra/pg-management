import uuid

from fastapi.testclient import TestClient
import pytest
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


def test_single_tenant_user_can_associate_with_multiple_owners_and_stay_isolated(
    client: TestClient,
    db_super_session: Session,
    db_session: Session,
) -> None:
    from datetime import date
    from sqlalchemy.exc import IntegrityError
    from app.database.rls import set_rls_context
    from app.models import PGProperty, Tenant

    ids_a = seed_owner_hierarchy(db_super_session, email_prefix="multi_o_a", slug="multi-pg-a")
    ids_b = seed_owner_hierarchy(db_super_session, email_prefix="multi_o_b", slug="multi-pg-b")
    for pid in (ids_a["property_id"], ids_b["property_id"]):
        prop = db_super_session.get(PGProperty, pid)
        assert prop is not None
        prop.status = "ACTIVE"
    db_super_session.commit()

    tok_a, _ = create_access_token(
        user_id=ids_a["owner_user_id"], role="PG_OWNER", owner_id=ids_a["owner_id"]
    )
    tok_b, _ = create_access_token(
        user_id=ids_b["owner_user_id"], role="PG_OWNER", owner_id=ids_b["owner_id"]
    )
    headers_a = {"Authorization": f"Bearer {tok_a}"}
    headers_b = {"Authorization": f"Bearer {tok_b}"}

    # Tenant self-registers with email & password (no owner invite).
    reg = client.post(
        "/api/v1/auth/register-tenant",
        json={
            "email": "shared.resident@example.com",
            "password": "TenantPassword123!",
            "full_name": "Shared Resident",
            "phone": "+919876543000",
        },
    )
    assert reg.status_code == 201
    user_id = reg.json()["data"]["user"]["id"]
    ten_headers = {"Authorization": f"Bearer {reg.json()['data']['access_token']}"}

    # Owner A adds this user -> links user_id to Owner A's tenant profile (T1).
    res_a = client.post(
        "/api/v1/tenants",
        headers=headers_a,
        json={"full_name": "Shared Resident", "email": "shared.resident@example.com", "phone": "+919876543000"},
    )
    assert res_a.status_code == 201
    t1_id = res_a.json()["data"]["id"]
    assert res_a.json()["data"]["user_id"] == user_id

    # Owner B ALSO adds the same user -> creates separate Tenant profile T2 under Owner B!
    res_b = client.post(
        "/api/v1/tenants",
        headers=headers_b,
        json={"full_name": "Shared Resident", "email": "shared.resident@example.com", "phone": "+919876543000"},
    )
    assert res_b.status_code == 201
    t2_id = res_b.json()["data"]["id"]
    assert t2_id != t1_id
    assert res_b.json()["data"]["user_id"] == user_id

    # Owner A cannot see T2 (404) and Owner B cannot see T1 (404).
    assert client.get(f"/api/v1/tenants/{t2_id}", headers=headers_a).status_code == 404
    assert client.get(f"/api/v1/tenants/{t1_id}", headers=headers_b).status_code == 404

    # Same owner cannot insert a duplicate (owner_id, user_id) row even at DB level.
    set_rls_context(
        db_session,
        user_id=ids_a["owner_user_id"],
        role="PG_OWNER",
        owner_id=ids_a["owner_id"],
    )
    dup = Tenant(
        owner_id=ids_a["owner_id"],
        user_id=uuid.UUID(user_id),
        full_name="Duplicate Link",
        phone="+919999988888",
        status="PROSPECT",
    )
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(dup)
            db_session.flush()

    # Owner A creates a booking on T1 and Owner B creates a booking on T2; the user sees BOTH!
    b1 = client.post(
        "/api/v1/bookings",
        headers=headers_a,
        json={
            "property_id": str(ids_a["property_id"]),
            "tenant_id": t1_id,
            "preferred_bed_id": str(ids_a["bed_id"]),
            "requested_start_date": date.today().isoformat(),
            "agreed_monthly_rent": "8500.00",
        },
    )
    b2 = client.post(
        "/api/v1/bookings",
        headers=headers_b,
        json={
            "property_id": str(ids_b["property_id"]),
            "tenant_id": t2_id,
            "preferred_bed_id": str(ids_b["bed_id"]),
            "requested_start_date": date.today().isoformat(),
            "agreed_monthly_rent": "9500.00",
        },
    )
    assert b1.status_code == 201 and b2.status_code == 201

    my_bookings = client.get("/api/v1/bookings/me", headers=ten_headers)
    assert my_bookings.status_code == 200
    assert {b["id"] for b in my_bookings.json()["data"]} == {
        b1.json()["data"]["id"],
        b2.json()["data"]["id"],
    }
