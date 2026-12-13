from datetime import date, datetime, timezone
import io
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import BedAllocation
from tests.conftest import seed_owner_hierarchy

VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _owner_headers(owner_dict: dict[str, uuid.UUID]) -> dict[str, str]:
    tok, _ = create_access_token(
        user_id=owner_dict["owner_user_id"],
        role="PG_OWNER",
        owner_id=owner_dict["owner_id"],
    )
    return {"Authorization": f"Bearer {tok}"}


def test_property_lifecycle_hierarchy_capacity_and_isolation(
    client: TestClient,
    db_super_session: Session,
) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="prop_a", slug="prop-a")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="prop_b", slug="prop-b")
    headers_a = _owner_headers(owner_a)
    headers_b = _owner_headers(owner_b)

    tenant_tok, _ = create_access_token(
        user_id=owner_a["tenant_user_id"],
        role="TENANT",
        tenant_id=owner_a["tenant_id"],
    )
    tenant_headers = {"Authorization": f"Bearer {tenant_tok}"}

    # Tenant calling owner property routes gets 403.
    assert client.get("/api/v1/properties", headers=tenant_headers).status_code == 403

    # Coordinates validation: one without the other fails 422.
    bad_geo = client.post(
        "/api/v1/properties",
        headers=headers_a,
        json={
            "name": "Geo Fail PG",
            "address_line1": "1 St",
            "city": "BLR",
            "state": "KA",
            "pincode": "560001",
            "latitude": "12.9716",
        },
    )
    assert bad_geo.status_code == 422

    # Create valid DRAFT property.
    create_res = client.post(
        "/api/v1/properties",
        headers=headers_a,
        json={
            "name": "Emerald Residency",
            "property_type": "CO_LIVING",
            "address_line1": "22 MG Road",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pincode": "560001",
            "latitude": "12.971600",
            "longitude": "77.594600",
        },
    )
    assert create_res.status_code == 201
    prop_id = create_res.json()["data"]["id"]
    assert create_res.json()["data"]["status"] == "DRAFT"

    # Duplicate property name per owner rejected (409).
    dup_res = client.post(
        "/api/v1/properties",
        headers=headers_a,
        json={
            "name": "emerald residency",
            "address_line1": "23 MG Road",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pincode": "560001",
        },
    )
    assert dup_res.status_code == 409

    # Cannot activate without at least one bed.
    no_bed_act = client.patch(
        f"/api/v1/properties/{prop_id}/status",
        headers=headers_a,
        json={"status": "ACTIVE"},
    )
    assert no_bed_act.status_code == 422

    # Build hierarchy: Building -> Floor -> Room (DOUBLE, cap=2) -> 2 Beds.
    b_res = client.post(f"/api/v1/properties/{prop_id}/buildings", headers=headers_a, json={"name": "Tower 1"})
    assert b_res.status_code == 201
    b_id = b_res.json()["data"]["id"]

    # Duplicate building name rejected (409).
    assert client.post(f"/api/v1/properties/{prop_id}/buildings", headers=headers_a, json={"name": "Tower 1"}).status_code == 409

    f_res = client.post(f"/api/v1/buildings/{b_id}/floors", headers=headers_a, json={"floor_number": 1, "name": "1st Floor"})
    assert f_res.status_code == 201
    f_id = f_res.json()["data"]["id"]

    # Invalid capacity for DOUBLE room (capacity=3) rejected (422).
    bad_room = client.post(
        f"/api/v1/floors/{f_id}/rooms",
        headers=headers_a,
        json={"room_number": "101", "room_type": "DOUBLE", "capacity": 3, "monthly_rent": "9000.00"},
    )
    assert bad_room.status_code == 422

    r_res = client.post(
        f"/api/v1/floors/{f_id}/rooms",
        headers=headers_a,
        json={"room_number": "101", "room_type": "DOUBLE", "capacity": 2, "monthly_rent": "9000.00"},
    )
    assert r_res.status_code == 201
    r_id = r_res.json()["data"]["id"]

    bed1_res = client.post(f"/api/v1/rooms/{r_id}/beds", headers=headers_a, json={"bed_number": "B1", "monthly_rent": "9000.00"})
    assert bed1_res.status_code == 201
    bed1_id = bed1_res.json()["data"]["id"]

    bed2_res = client.post(f"/api/v1/rooms/{r_id}/beds", headers=headers_a, json={"bed_number": "B2", "monthly_rent": "9500.00"})
    assert bed2_res.status_code == 201

    # 3rd bed exceeds room capacity=2 -> 409.
    bed3_res = client.post(f"/api/v1/rooms/{r_id}/beds", headers=headers_a, json={"bed_number": "B3", "monthly_rent": "9500.00"})
    assert bed3_res.status_code == 409

    # Activate property now succeeds!
    act_res = client.patch(f"/api/v1/properties/{prop_id}/status", headers=headers_a, json={"status": "ACTIVE"})
    assert act_res.status_code == 200
    assert act_res.json()["data"]["status"] == "ACTIVE"
    assert act_res.json()["data"]["bed_counts"]["total_beds"] == 2

    # Cannot delete ACTIVE property (only DRAFT deletable).
    assert client.delete(f"/api/v1/properties/{prop_id}", headers=headers_a).status_code == 409

    # Manual bed status toggle AVAILABLE <-> MAINTENANCE works; setting OCCUPIED fails 422.
    assert client.patch(f"/api/v1/beds/{bed1_id}", headers=headers_a, json={"status": "MAINTENANCE"}).status_code == 200
    assert client.patch(f"/api/v1/beds/{bed1_id}", headers=headers_a, json={"status": "OCCUPIED"}).status_code == 422
    assert client.patch(f"/api/v1/beds/{bed1_id}", headers=headers_a, json={"status": "AVAILABLE"}).status_code == 200

    # Availability filter by max_rent=9000 returns only B1.
    avail = client.get(
        f"/api/v1/properties/{prop_id}/availability?start_date=2026-03-01&room_type=DOUBLE&max_rent=9000",
        headers=headers_a,
    )
    assert avail.status_code == 200
    assert [b["bed_number"] for b in avail.json()["data"]] == ["B1"]

    # Owner B gets 404 on every Owner A endpoint!
    assert client.get(f"/api/v1/properties/{prop_id}", headers=headers_b).status_code == 404
    assert client.put(f"/api/v1/properties/{prop_id}", headers=headers_b, json={"name": "Hijack"}).status_code == 404
    assert client.delete(f"/api/v1/properties/{prop_id}", headers=headers_b).status_code == 404
    assert client.post(f"/api/v1/properties/{prop_id}/buildings", headers=headers_b, json={"name": "X"}).status_code == 404
    assert client.post(f"/api/v1/buildings/{b_id}/floors", headers=headers_b, json={"floor_number": 9, "name": "X"}).status_code == 404
    assert client.post(f"/api/v1/floors/{f_id}/rooms", headers=headers_b, json={"room_number": "9", "room_type": "SINGLE", "capacity": 1, "monthly_rent": "1"}).status_code == 404
    assert client.post(f"/api/v1/rooms/{r_id}/beds", headers=headers_b, json={"bed_number": "X", "monthly_rent": "1"}).status_code == 404
    assert client.patch(f"/api/v1/beds/{bed1_id}", headers=headers_b, json={"status": "MAINTENANCE"}).status_code == 404
    assert client.get(f"/api/v1/properties/{prop_id}/availability?start_date=2026-03-01", headers=headers_b).status_code == 404


def test_property_archive_rules_and_image_upload_validation(
    client: TestClient,
    db_super_session: Session,
) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="img_a", slug="img-a")
    headers_a = _owner_headers(owner_a)

    # Create a DRAFT property for delete test & image test.
    draft_res = client.post(
        "/api/v1/properties",
        headers=headers_a,
        json={"name": "Draft PG", "address_line1": "1 Rd", "city": "BLR", "state": "KA", "pincode": "560001"},
    )
    draft_id = draft_res.json()["data"]["id"]

    # Fake PNG magic bytes rejected (422).
    bad_img = client.post(
        f"/api/v1/properties/{draft_id}/images",
        headers=headers_a,
        files={"file": ("evil.png", io.BytesIO(b"not-a-png"), "image/png")},
    )
    assert bad_img.status_code == 422
    assert bad_img.json()["error_code"] == "INVALID_FILE_MAGIC"

    # Valid PNG upload succeeds (up to 10; 11th rejected).
    for idx in range(10):
        up = client.post(
            f"/api/v1/properties/{draft_id}/images",
            headers=headers_a,
            files={"file": (f"photo_{idx}.png", io.BytesIO(VALID_PNG), "image/png")},
            data={"caption": f"Photo {idx}", "is_primary": "true" if idx == 0 else "false"},
        )
        assert up.status_code == 201

    eleventh = client.post(
        f"/api/v1/properties/{draft_id}/images",
        headers=headers_a,
        files={"file": ("photo_11.png", io.BytesIO(VALID_PNG), "image/png")},
    )
    assert eleventh.status_code == 422
    assert eleventh.json()["error_code"] == "MAX_PROPERTY_IMAGES_EXCEEDED"

    # Deleting DRAFT property succeeds.
    assert client.delete(f"/api/v1/properties/{draft_id}", headers=headers_a).status_code == 200

    # Active allocation blocks archiving.
    alloc = BedAllocation(
        owner_id=owner_a["owner_id"],
        property_id=owner_a["property_id"],
        tenant_id=owner_a["tenant_id"],
        bed_id=owner_a["bed_id"],
        start_date=date(2026, 1, 1),
        monthly_rent=10000,
        status="ACTIVE",
        checked_in_at=datetime.now(timezone.utc),
        checked_in_by=owner_a["owner_user_id"],
    )
    db_super_session.add(alloc)
    db_super_session.commit()

    arch_blocked = client.patch(
        f"/api/v1/properties/{owner_a['property_id']}/status",
        headers=headers_a,
        json={"status": "ARCHIVED"},
    )
    assert arch_blocked.status_code == 409
