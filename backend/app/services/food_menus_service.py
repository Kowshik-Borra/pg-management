from decimal import Decimal
import uuid

from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.database.rls import set_public_rls_context
from app.repositories.food_menus_repository import FoodMenuRepository
from app.schemas.food_menus import (
    FoodMenuItemOut,
    FoodMenuUpsert,
    OwnerFoodMenuOut,
    PublicFoodMenuOut,
)
from app.services.audit_service import AuditService
from app.services.isolation import require_owner_context


class OwnerFoodMenuService:
    """Owner-scoped service for managing weekly property food menus."""

    def __init__(self, db: Session, identity: AuthenticatedIdentity) -> None:
        self.ctx = require_owner_context(identity)
        self.db = db
        self.identity = identity
        self.repo = FoodMenuRepository(db)
        self.audit = AuditService(db)

    def _build_owner_out(self, property_id: uuid.UUID) -> OwnerFoodMenuOut:
        prop = self.repo.get_property_for_owner_or_404(property_id, self.ctx.owner_id)
        listing = self.repo.get_listing_for_owner(self.ctx.owner_id, prop.id)
        menu = self.repo.get_menu_by_property(self.ctx.owner_id, prop.id)
        items = self.repo.list_items(self.ctx.owner_id, menu.id) if menu is not None else []
        return OwnerFoodMenuOut(
            property_id=prop.id,
            property_name=prop.name,
            menu_id=menu.id if menu else None,
            is_published=menu.is_published if menu else False,
            notes=menu.notes if menu else None,
            food_availability=listing.food_availability if listing else "NOT_AVAILABLE",
            food_monthly_charge=listing.food_monthly_charge if listing else Decimal("0.00"),
            items=[FoodMenuItemOut.model_validate(i) for i in items],
        )

    def get_food_menu(self, property_id: uuid.UUID) -> OwnerFoodMenuOut:
        return self._build_owner_out(property_id)

    def save_food_menu(
        self,
        property_id: uuid.UUID,
        payload: FoodMenuUpsert,
        *,
        ip_address: str | None = None,
    ) -> OwnerFoodMenuOut:
        prop = self.repo.get_property_for_owner_or_404(property_id, self.ctx.owner_id)
        if prop.status == "ARCHIVED":
            raise ConflictError("Archived properties cannot modify food menus", error_code="PROPERTY_ARCHIVED")

        if payload.food_availability is not None or payload.food_monthly_charge is not None:
            listing = self.repo.get_or_create_listing(self.ctx.owner_id, prop.id)
            if payload.food_availability is not None:
                listing.food_availability = payload.food_availability
            if payload.food_monthly_charge is not None:
                listing.food_monthly_charge = payload.food_monthly_charge

        menu = self.repo.get_or_create_menu(self.ctx.owner_id, prop.id)
        menu.notes = payload.notes.strip() if payload.notes else None
        if payload.is_published is not None:
            if payload.is_published and len(payload.items) == 0:
                raise ValidationAppError(
                    "Add at least one meal item before publishing the weekly menu",
                    error_code="EMPTY_FOOD_MENU",
                )
            menu.is_published = payload.is_published

        self.repo.replace_items(
            owner_id=self.ctx.owner_id,
            property_id=prop.id,
            food_menu_id=menu.id,
            items=[item.model_dump() for item in payload.items],
        )

        self.audit.record(
            owner_id=self.ctx.owner_id,
            actor_user_id=self.ctx.user_id,
            actor_role=self.identity.role,
            action="FOOD_MENU_UPDATED",
            entity_type="food_menus",
            entity_id=menu.id,
            new_values={
                "property_id": str(prop.id),
                "item_count": len(payload.items),
                "is_published": menu.is_published,
            },
            ip_address=ip_address,
        )
        self.db.flush()
        result = self._build_owner_out(prop.id)
        self.db.commit()
        return result

    def set_publish_state(
        self,
        property_id: uuid.UUID,
        *,
        is_published: bool,
        ip_address: str | None = None,
    ) -> OwnerFoodMenuOut:
        prop = self.repo.get_property_for_owner_or_404(property_id, self.ctx.owner_id)
        if prop.status == "ARCHIVED":
            raise ConflictError("Archived properties cannot change menu publish status", error_code="PROPERTY_ARCHIVED")

        menu = self.repo.get_or_create_menu(self.ctx.owner_id, prop.id)
        items = self.repo.list_items(self.ctx.owner_id, menu.id)
        if is_published and len(items) == 0:
            raise ValidationAppError(
                "Add at least one meal item before publishing the weekly menu",
                error_code="EMPTY_FOOD_MENU",
            )

        menu.is_published = is_published
        self.audit.record(
            owner_id=self.ctx.owner_id,
            actor_user_id=self.ctx.user_id,
            actor_role=self.identity.role,
            action="FOOD_MENU_PUBLISHED" if is_published else "FOOD_MENU_UNPUBLISHED",
            entity_type="food_menus",
            entity_id=menu.id,
            new_values={"property_id": str(prop.id), "is_published": is_published},
            ip_address=ip_address,
        )
        self.db.flush()
        result = self._build_owner_out(prop.id)
        self.db.commit()
        return result


class PublicFoodMenuService:
    """Anonymous service returning published weekly menus for publicly listed properties."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = FoodMenuRepository(db)

    def get_public_food_menu(self, slug: str) -> PublicFoodMenuOut:
        set_public_rls_context(self.db)
        found = self.repo.get_public_listing_and_menu_by_slug(slug)
        if found is None:
            raise NotFoundError("Property listing not found", error_code="LISTING_NOT_FOUND")
        prop, listing, menu, items = found
        return PublicFoodMenuOut(
            property_slug=prop.slug,
            property_name=prop.name,
            is_published=bool(menu is not None and menu.is_published),
            food_availability=listing.food_availability,
            food_monthly_charge=listing.food_monthly_charge,
            notes=menu.notes if menu else None,
            items=[FoodMenuItemOut.model_validate(i) for i in items],
        )
