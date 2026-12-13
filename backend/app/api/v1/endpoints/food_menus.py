import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, require_roles
from app.database.connection import get_db
from app.schemas.common import ApiResponse
from app.schemas.food_menus import FoodMenuPublishRequest, FoodMenuUpsert, OwnerFoodMenuOut
from app.services.food_menus_service import OwnerFoodMenuService

router = APIRouter(
    prefix="/properties",
    tags=["food-menus"],
    dependencies=[Depends(require_roles("PG_OWNER"))],
)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/{property_id}/food-menu", response_model=ApiResponse[OwnerFoodMenuOut])
def get_owner_food_menu(
    property_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[OwnerFoodMenuOut]:
    menu = OwnerFoodMenuService(db, identity).get_food_menu(property_id)
    return ApiResponse(success=True, message="Weekly food menu fetched", data=menu)


@router.put("/{property_id}/food-menu", response_model=ApiResponse[OwnerFoodMenuOut])
def save_owner_food_menu(
    property_id: uuid.UUID,
    payload: FoodMenuUpsert,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[OwnerFoodMenuOut]:
    menu = OwnerFoodMenuService(db, identity).save_food_menu(
        property_id,
        payload,
        ip_address=_client_ip(request),
    )
    return ApiResponse(success=True, message="Weekly food menu saved", data=menu)


@router.patch("/{property_id}/food-menu/publish", response_model=ApiResponse[OwnerFoodMenuOut])
def publish_owner_food_menu(
    property_id: uuid.UUID,
    payload: FoodMenuPublishRequest,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[OwnerFoodMenuOut]:
    menu = OwnerFoodMenuService(db, identity).set_publish_state(
        property_id,
        is_published=payload.is_published,
        ip_address=_client_ip(request),
    )
    msg = "Weekly food menu published" if payload.is_published else "Weekly food menu unpublished"
    return ApiResponse(success=True, message=msg, data=menu)
