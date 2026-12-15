from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, get_optional_current_user
from app.core.config import get_settings
from app.core.rate_limit import rate_limit_dependency
from app.database.connection import get_db
from app.schemas.common import ApiResponse, PaginationParams
from app.schemas.discovery import (
    FoodAvailability,
    PropertyTypeFilter,
    PublicPropertyCardOut,
    PublicPropertyDetailOut,
    RoomTypeFilter,
)
from app.schemas.food_menus import PublicFoodMenuOut
from app.schemas.inquiries import PublicEnquiryCreate, PublicEnquiryOut
from app.services.discovery_service import PublicDiscoveryService
from app.services.food_menus_service import PublicFoodMenuService
from app.services.inquiries_service import PublicEnquiryService

router = APIRouter(prefix="/public", tags=["public-discovery"])

_enquiry_rate_limit = rate_limit_dependency(
    scope="public_enquiry",
    limit_getter=lambda: get_settings().enquiry_rate_limit_per_minute,
)


@router.get("/properties", response_model=ApiResponse[list[PublicPropertyCardOut]])
def search_public_properties(
    pagination: PaginationParams = Depends(),
    q: str | None = Query(default=None, max_length=120),
    city: str | None = Query(default=None, max_length=100),
    locality: str | None = Query(default=None, max_length=120),
    pg_type: PropertyTypeFilter | None = Query(default=None),
    food_availability: FoodAvailability | None = Query(default=None),
    min_rent: Decimal | None = Query(default=None, ge=Decimal("0.00")),
    max_rent: Decimal | None = Query(default=None, ge=Decimal("0.00")),
    room_type: RoomTypeFilter | None = Query(default=None),
    amenities: str | None = Query(default=None, description="Comma-separated amenity codes"),
    move_in_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> ApiResponse[list[PublicPropertyCardOut]]:
    items, total = PublicDiscoveryService(db).search_properties(
        offset=pagination.offset,
        limit=pagination.page_size,
        q=q,
        city=city,
        locality=locality,
        pg_type=pg_type,
        food_availability=food_availability,
        min_rent=min_rent,
        max_rent=max_rent,
        room_type=room_type,
        amenities=amenities,
        move_in_date=move_in_date,
        end_date=end_date,
    )
    return ApiResponse(
        success=True,
        message="Published properties fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.get("/properties/featured", response_model=ApiResponse[list[PublicPropertyCardOut]])
def get_featured_public_properties(
    limit: int = Query(default=6, ge=1, le=20),
    db: Session = Depends(get_db),
) -> ApiResponse[list[PublicPropertyCardOut]]:
    items = PublicDiscoveryService(db).get_featured_properties(limit=limit)
    return ApiResponse(success=True, message="Featured properties fetched", data=items)


@router.get("/properties/recent", response_model=ApiResponse[list[PublicPropertyCardOut]])
def get_recent_public_properties(
    limit: int = Query(default=6, ge=1, le=20),
    db: Session = Depends(get_db),
) -> ApiResponse[list[PublicPropertyCardOut]]:
    items = PublicDiscoveryService(db).get_recent_properties(limit=limit)
    return ApiResponse(success=True, message="Recent properties fetched", data=items)


@router.get("/properties/{slug}", response_model=ApiResponse[PublicPropertyDetailOut])
def get_public_property_detail(
    slug: str,
    move_in_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> ApiResponse[PublicPropertyDetailOut]:
    detail = PublicDiscoveryService(db).get_property_detail(
        slug,
        move_in_date=move_in_date,
        end_date=end_date,
    )
    return ApiResponse(success=True, message="Property details fetched", data=detail)


@router.get("/properties/{slug}/food-menu", response_model=ApiResponse[PublicFoodMenuOut])
def get_public_property_food_menu(
    slug: str,
    db: Session = Depends(get_db),
) -> ApiResponse[PublicFoodMenuOut]:
    menu = PublicFoodMenuService(db).get_public_food_menu(slug)
    return ApiResponse(success=True, message="Weekly food menu fetched", data=menu)


@router.post(
    "/properties/{slug}/enquiries",
    response_model=ApiResponse[PublicEnquiryOut],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_enquiry_rate_limit)],
)
def submit_public_booking_enquiry(
    slug: str,
    payload: PublicEnquiryCreate,
    request: Request,
    identity: AuthenticatedIdentity | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[PublicEnquiryOut]:
    client_ip = request.client.host if request.client else None
    out = PublicEnquiryService(db).submit_enquiry(
        slug,
        payload,
        ip_address=client_ip,
        user_id=identity.user_id if identity is not None else None,
    )
    return ApiResponse(success=True, message="Booking enquiry submitted", data=out)
