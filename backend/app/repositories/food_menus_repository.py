from decimal import Decimal
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.discovery import FoodMenu, FoodMenuItem, PropertyListing
from app.models.property import PGProperty

_MEAL_ORDER = {"BREAKFAST": 1, "LUNCH": 2, "SNACKS": 3, "DINNER": 4}


class FoodMenuRepository:
    """Data-access layer for property-scoped weekly food menus."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_property_for_owner_or_404(self, property_id: uuid.UUID, owner_id: uuid.UUID) -> PGProperty:
        prop = self.db.scalar(
            select(PGProperty).where(PGProperty.id == property_id, PGProperty.owner_id == owner_id)
        )
        if prop is None:
            raise NotFoundError("Property not found")
        return prop

    def get_listing_for_owner(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> PropertyListing | None:
        return self.db.scalar(
            select(PropertyListing).where(
                PropertyListing.owner_id == owner_id,
                PropertyListing.property_id == property_id,
            )
        )

    def get_or_create_listing(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> PropertyListing:
        listing = self.get_listing_for_owner(owner_id, property_id)
        if listing is None:
            listing = PropertyListing(
                owner_id=owner_id,
                property_id=property_id,
                is_published=False,
                food_availability="NOT_AVAILABLE",
                food_monthly_charge=Decimal("0.00"),
            )
            self.db.add(listing)
            self.db.flush()
        return listing

    def get_menu_by_property(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> FoodMenu | None:
        return self.db.scalar(
            select(FoodMenu).where(
                FoodMenu.owner_id == owner_id,
                FoodMenu.property_id == property_id,
            )
        )

    def get_or_create_menu(self, owner_id: uuid.UUID, property_id: uuid.UUID) -> FoodMenu:
        menu = self.get_menu_by_property(owner_id, property_id)
        if menu is None:
            menu = FoodMenu(owner_id=owner_id, property_id=property_id, is_published=False)
            self.db.add(menu)
            self.db.flush()
        return menu

    def list_items(self, owner_id: uuid.UUID, food_menu_id: uuid.UUID) -> list[FoodMenuItem]:
        rows = list(
            self.db.scalars(
                select(FoodMenuItem)
                .where(
                    FoodMenuItem.owner_id == owner_id,
                    FoodMenuItem.food_menu_id == food_menu_id,
                )
                .order_by(FoodMenuItem.day_of_week.asc())
            ).all()
        )
        rows.sort(key=lambda r: (r.day_of_week, _MEAL_ORDER.get(r.meal_type, 99)))
        return rows

    def replace_items(
        self,
        *,
        owner_id: uuid.UUID,
        property_id: uuid.UUID,
        food_menu_id: uuid.UUID,
        items: list[dict],
    ) -> list[FoodMenuItem]:
        self.db.execute(
            delete(FoodMenuItem).where(
                FoodMenuItem.owner_id == owner_id,
                FoodMenuItem.food_menu_id == food_menu_id,
            )
        )
        seen_slots: set[tuple[int, str]] = set()
        created: list[FoodMenuItem] = []
        for item in items:
            slot = (int(item["day_of_week"]), str(item["meal_type"]))
            if slot in seen_slots:
                continue
            seen_slots.add(slot)
            row = FoodMenuItem(
                owner_id=owner_id,
                property_id=property_id,
                food_menu_id=food_menu_id,
                day_of_week=slot[0],
                meal_type=slot[1],
                item_description=item["item_description"].strip(),
                diet_type=item["diet_type"],
            )
            self.db.add(row)
            created.append(row)
        self.db.flush()
        created.sort(key=lambda r: (r.day_of_week, _MEAL_ORDER.get(r.meal_type, 99)))
        return created

    # --- Public Read Queries (must run under PUBLIC RLS context) ---

    def get_public_listing_and_menu_by_slug(
        self, slug: str
    ) -> tuple[PGProperty, PropertyListing, FoodMenu | None, list[FoodMenuItem]] | None:
        row = self.db.execute(
            select(PGProperty, PropertyListing)
            .join(PropertyListing, PropertyListing.property_id == PGProperty.id)
            .where(PGProperty.slug == slug, PropertyListing.is_published.is_(True))
        ).first()
        if row is None:
            return None
        prop, listing = row[0], row[1]

        menu = self.db.scalar(
            select(FoodMenu).where(
                FoodMenu.property_id == prop.id,
                FoodMenu.is_published.is_(True),
            )
        )
        items: list[FoodMenuItem] = []
        if menu is not None:
            items = list(
                self.db.scalars(
                    select(FoodMenuItem)
                    .where(FoodMenuItem.food_menu_id == menu.id)
                    .order_by(FoodMenuItem.day_of_week.asc())
                ).all()
            )
            items.sort(key=lambda r: (r.day_of_week, _MEAL_ORDER.get(r.meal_type, 99)))
        return prop, listing, menu, items
