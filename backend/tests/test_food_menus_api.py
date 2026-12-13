from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import PGProperty
from tests.conftest import seed_owner_hierarchy


def _owner_headers(owner_dict: dict[str, uuid.UUID]) -> dict[str, str]:
    tok, _ = create_access_token(
        user_id=owner_dict["owner_user_id"],
        role="PG_OWNER",
        owner_id=owner_dict["owner_id"],
    )
    return {"Authorization": f"Bearer {tok}"}


def test_owner_weekly_food_menu_crud_publish_isolation_and_public_display(
    client: TestClient,
    db_super_session: Session,
) -> None:
    owner_a = seed_owner_hierarchy(db_super_session, email_prefix="menu_a", slug="menu-pg-a")
    owner_b = seed_owner_hierarchy(db_super_session, email_prefix="menu_b", slug="menu-pg-b")

    prop_a = db_super_session.get(PGProperty, owner_a["property_id"])
    assert prop_a is not None
    prop_a.status = "ACTIVE"
    db_super_session.commit()

    headers_a = _owner_headers(owner_a)
    headers_b = _owner_headers(owner_b)
    tenant_tok, _ = create_access_token(
        user_id=owner_a["tenant_user_id"],
        role="TENANT",
        tenant_id=owner_a["tenant_id"],
    )
    tenant_headers = {"Authorization": f"Bearer {tenant_tok}"}

    # Property is not publicly listed yet -> public menu returns 404.
    assert client.get("/api/v1/public/properties/menu-pg-a/food-menu").status_code == 404

    # Publish property listing A.
    assert client.patch(
        f"/api/v1/properties/{prop_a.id}/listing/publish",
        headers=headers_a,
        json={"is_published": True},
    ).status_code == 200

    # Empty food menu cannot be published.
    empty_pub = client.patch(
        f"/api/v1/properties/{prop_a.id}/food-menu/publish",
        headers=headers_a,
        json={"is_published": True},
    )
    assert empty_pub.status_code == 422
    assert empty_pub.json()["error_code"] == "EMPTY_FOOD_MENU"

    # Public menu returns is_published=False and empty items before publishing.
    pre_pub = client.get("/api/v1/public/properties/menu-pg-a/food-menu")
    assert pre_pub.status_code == 200
    assert pre_pub.json()["data"]["is_published"] is False
    assert pre_pub.json()["data"]["items"] == []

    # Save weekly items across Monday & Sunday with Veg / Non-Veg / Both indicators + optional charge.
    save_res = client.put(
        f"/api/v1/properties/{prop_a.id}/food-menu",
        headers=headers_a,
        json={
            "notes": "Breakfast 7:30-9:30 AM, Dinner 8:00-9:30 PM",
            "food_availability": "OPTIONAL",
            "food_monthly_charge": "2800.00",
            "items": [
                {
                    "day_of_week": 1,
                    "meal_type": "BREAKFAST",
                    "item_description": "Idli, Vada & Chutney",
                    "diet_type": "VEG",
                },
                {
                    "day_of_week": 7,
                    "meal_type": "LUNCH",
                    "item_description": "Paneer Pulao / Chicken Curry",
                    "diet_type": "VEG_AND_NON_VEG",
                },
                {
                    "day_of_week": 3,
                    "meal_type": "DINNER",
                    "item_description": "Egg Curry & Chapati",
                    "diet_type": "NON_VEG",
                },
            ],
        },
    )
    assert save_res.status_code == 200
    saved = save_res.json()["data"]
    assert len(saved["items"]) == 3
    assert saved["food_availability"] == "OPTIONAL"
    assert Decimal(saved["food_monthly_charge"]) == Decimal("2800.00")

    # Still unpublished -> public items stay empty.
    assert client.get("/api/v1/public/properties/menu-pg-a/food-menu").json()["data"]["items"] == []

    # Publish weekly menu.
    pub_res = client.patch(
        f"/api/v1/properties/{prop_a.id}/food-menu/publish",
        headers=headers_a,
        json={"is_published": True},
    )
    assert pub_res.status_code == 200
    assert pub_res.json()["data"]["is_published"] is True

    # Public food-menu returns published items cleanly without owner_id.
    pub_menu = client.get("/api/v1/public/properties/menu-pg-a/food-menu")
    assert pub_menu.status_code == 200
    menu_data = pub_menu.json()["data"]
    assert menu_data["is_published"] is True
    assert len(menu_data["items"]) == 3
    assert menu_data["items"][0]["day_of_week"] == 1
    assert menu_data["items"][0]["meal_type"] == "BREAKFAST"
    assert "owner_id" not in menu_data

    # Cross-owner returns 404; Tenant returns 403.
    assert client.get(f"/api/v1/properties/{prop_a.id}/food-menu", headers=headers_b).status_code == 404
    assert client.put(
        f"/api/v1/properties/{prop_a.id}/food-menu",
        headers=headers_b,
        json={"items": []},
    ).status_code == 404
    assert client.patch(
        f"/api/v1/properties/{prop_a.id}/food-menu/publish",
        headers=headers_b,
        json={"is_published": False},
    ).status_code == 404
    assert client.get(f"/api/v1/properties/{prop_a.id}/food-menu", headers=tenant_headers).status_code == 403
