from datetime import date
from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import Bed, BedAllocation, Floor, PGProperty, Room
from tests.conftest import seed_owner_hierarchy


def _owner_headers(owner_dict: dict[str, uuid.UUID]) -> dict[str, str]:
    tok, _ = create_access_token(
        user_id=owner_dict["owner_user_id"],
        role="PG_OWNER",
        owner_id=owner_dict["owner_id"],
    )
    return {"Authorization": f"Bearer {tok}"}


def test_owner_listing_publish_rules_amenities_and_isolation(
    client: TestClient,
    db_super_session: Session,
) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="list_a", slug="list-a")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="list_b", slug="list-b")
    headers_a = _owner_headers(owner_a)
    headers_b = _owner_headers(owner_b)

    tenant_tok, _ = create_access_token(
        user_id=owner_a["tenant_user_id"],
        role="TENANT",
        tenant_id=owner_a["tenant_id"],
    )
    tenant_headers = {"Authorization": f"Bearer {tenant_tok}"}

    # Public search returns empty cleanly before any property is published.
    empty_res = client.get("/api/v1/public/properties")
    assert empty_res.status_code == 200
    assert empty_res.json()["data"] == []
    assert empty_res.json()["meta"]["total_items"] == 0

    prop_id = owner_a["property_id"]
    # Property starts as DRAFT: publishing must be blocked (409).
    pub_draft = client.patch(
        f"/api/v1/properties/{prop_id}/listing/publish",
        headers=headers_a,
        json={"is_published": True},
    )
    assert pub_draft.status_code == 409
    assert pub_draft.json()["error_code"] == "PROPERTY_NOT_ACTIVE"

    # Activate property A via service/API; mark bed maintenance temporarily -> cannot publish without bookable beds.
    assert client.patch(
        f"/api/v1/properties/{prop_id}/status",
        headers=headers_a,
        json={"status": "ACTIVE"},
    ).status_code == 200
    assert client.patch(
        f"/api/v1/beds/{owner_a['bed_id']}",
        headers=headers_a,
        json={"status": "MAINTENANCE"},
    ).status_code == 200
    pub_no_beds = client.patch(
        f"/api/v1/properties/{prop_id}/listing/publish",
        headers=headers_a,
        json={"is_published": True},
    )
    assert pub_no_beds.status_code == 422
    assert pub_no_beds.json()["error_code"] == "NO_BOOKABLE_BEDS"

    # Restore bed to AVAILABLE, update listing + amenities, and publish.
    assert client.patch(
        f"/api/v1/beds/{owner_a['bed_id']}",
        headers=headers_a,
        json={"status": "AVAILABLE"},
    ).status_code == 200

    upd_res = client.put(
        f"/api/v1/properties/{prop_id}/listing",
        headers=headers_a,
        json={
            "tagline": "Quiet PG near metro station",
            "locality": "Koramangala 4th Block",
            "food_availability": "INCLUDED",
            "food_monthly_charge": "0.00",
            "amenities": [
                {"code": "wifi", "label": "High-Speed Wi-Fi", "category": "CONNECTIVITY"},
                {"code": "cctv", "label": "24/7 CCTV", "category": "SECURITY"},
            ],
        },
    )
    assert upd_res.status_code == 200
    assert len(upd_res.json()["data"]["amenities"]) == 2

    pub_ok = client.patch(
        f"/api/v1/properties/{prop_id}/listing/publish",
        headers=headers_a,
        json={"is_published": True},
    )
    assert pub_ok.status_code == 200
    assert pub_ok.json()["data"]["is_published"] is True

    # Cross-owner returns 404; Tenant returns 403.
    assert client.get(f"/api/v1/properties/{prop_id}/listing", headers=headers_b).status_code == 404
    assert client.put(f"/api/v1/properties/{prop_id}/listing", headers=headers_b, json={"tagline": "x"}).status_code == 404
    assert client.patch(f"/api/v1/properties/{prop_id}/listing/publish", headers=headers_b, json={"is_published": False}).status_code == 404
    assert client.get(f"/api/v1/properties/{prop_id}/listing", headers=tenant_headers).status_code == 403


def test_public_search_filters_availability_and_privacy_boundary(
    client: TestClient,
    db_super_session: Session,
) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="pub_s_a", slug="sunrise-koramangala")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="pub_s_b", slug="pearl-womens-indiranagar")

    prop_a = db_super_session.get(PGProperty, owner_a["property_id"])
    prop_b = db_super_session.get(PGProperty, owner_b["property_id"])
    assert prop_a is not None and prop_b is not None
    prop_a.name = "Sunrise Co-Living"
    prop_a.property_type = "CO_LIVING"
    prop_a.city = "Bengaluru"
    prop_a.latitude = Decimal("12.935200")
    prop_a.longitude = Decimal("77.624500")
    prop_a.house_rules = ["No smoking indoors", "Quiet hours after 10 PM"]
    prop_a.status = "ACTIVE"

    prop_b.name = "Pearl Womens Stay"
    prop_b.property_type = "WOMENS"
    prop_b.city = "Hyderabad"
    prop_b.status = "ACTIVE"

    # Give Owner B a SINGLE room priced lower (7000) to verify sharing & rent filters.
    room_b = db_super_session.get(Room, owner_b["room_id"])
    bed_b = db_super_session.get(Bed, owner_b["bed_id"])
    assert room_b is not None and bed_b is not None
    room_b.room_type = "SINGLE"
    room_b.capacity = 1
    room_b.monthly_rent = Decimal("7000.00")
    bed_b.monthly_rent = Decimal("7000.00")

    # Reserve Owner A's bed for July 2026 via RESERVED BedAllocation.
    db_super_session.add(
        BedAllocation(
            owner_id=owner_a["owner_id"],
            property_id=prop_a.id,
            tenant_id=owner_a["tenant_id"],
            bed_id=owner_a["bed_id"],
            start_date=date(2026, 7, 1),
            end_date=date(2026, 8, 1),
            monthly_rent=Decimal("10000.00"),
            status="RESERVED",
        )
    )
    db_super_session.commit()

    headers_a = _owner_headers(owner_a)
    headers_b = _owner_headers(owner_b)

    assert client.put(
        f"/api/v1/properties/{prop_a.id}/listing",
        headers=headers_a,
        json={
            "tagline": "Modern co-living",
            "locality": "Koramangala",
            "food_availability": "INCLUDED",
            "amenities": [{"code": "WIFI", "label": "Wi-Fi", "category": "CONNECTIVITY"}],
        },
    ).status_code == 200
    assert client.patch(f"/api/v1/properties/{prop_a.id}/listing/publish", headers=headers_a, json={"is_published": True}).status_code == 200

    assert client.put(
        f"/api/v1/properties/{prop_b.id}/listing",
        headers=headers_b,
        json={
            "tagline": "Safe womens PG",
            "locality": "Madhapur",
            "food_availability": "OPTIONAL",
            "food_monthly_charge": "2500.00",
            "amenities": [{"code": "CCTV", "label": "CCTV", "category": "SECURITY"}],
        },
    ).status_code == 200
    assert client.patch(f"/api/v1/properties/{prop_b.id}/listing/publish", headers=headers_b, json={"is_published": True}).status_code == 200

    # 1. Featured & Recent return real published properties.
    feat = client.get("/api/v1/public/properties/featured")
    assert feat.status_code == 200
    assert len(feat.json()["data"]) == 2
    rec = client.get("/api/v1/public/properties/recent")
    assert rec.status_code == 200
    assert len(rec.json()["data"]) == 2

    # 2. Filter by city, pg_type, max_rent, and amenities (coordinates exposed for map view when present).
    blr = client.get("/api/v1/public/properties?city=Bengaluru&amenities=WIFI")
    assert blr.status_code == 200
    assert [p["slug"] for p in blr.json()["data"]] == ["sunrise-koramangala"]
    assert Decimal(blr.json()["data"][0]["latitude"]) == Decimal("12.935200")
    assert Decimal(blr.json()["data"][0]["longitude"]) == Decimal("77.624500")

    budget = client.get("/api/v1/public/properties?pg_type=WOMENS&max_rent=7500")
    assert budget.status_code == 200
    assert [p["slug"] for p in budget.json()["data"]] == ["pearl-womens-indiranagar"]
    assert budget.json()["data"][0]["latitude"] is None

    # 3. Date-aware availability on search and detail views (July booked -> 0 available; Aug open -> 1 available).
    july_search = client.get("/api/v1/public/properties?city=Bengaluru&move_in_date=2026-07-05&end_date=2026-07-20")
    assert july_search.status_code == 200
    assert july_search.json()["data"] == []

    aug_search = client.get("/api/v1/public/properties?city=Bengaluru&move_in_date=2026-08-05&end_date=2026-08-20")
    assert aug_search.status_code == 200
    assert len(aug_search.json()["data"]) == 1
    assert aug_search.json()["data"][0]["available_beds"] == 1

    det_july = client.get("/api/v1/public/properties/sunrise-koramangala?move_in_date=2026-07-10&end_date=2026-07-15")
    assert det_july.status_code == 200
    detail = det_july.json()["data"]
    assert detail["available_beds"] == 0
    assert detail["total_beds"] == 1
    assert "owner_id" not in detail
    assert "tenant_id" not in detail
    assert detail["house_rules"] == ["No smoking indoors", "Quiet hours after 10 PM"]

    det_aug = client.get("/api/v1/public/properties/sunrise-koramangala?move_in_date=2026-08-10&end_date=2026-08-15")
    assert det_aug.status_code == 200
    assert det_aug.json()["data"]["available_beds"] == 1

    # 4. Archiving Owner B property auto-unpublishes it cleanly (404 publicly).
    assert client.patch(f"/api/v1/properties/{prop_b.id}/status", headers=headers_b, json={"status": "ARCHIVED"}).status_code == 200
    assert client.get("/api/v1/public/properties/pearl-womens-indiranagar").status_code == 404
