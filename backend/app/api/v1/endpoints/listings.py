import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, require_roles
from app.database.connection import get_db
from app.schemas.common import ApiResponse
from app.schemas.discovery import ListingPublishRequest, ListingUpdate, OwnerListingOut
from app.services.discovery_service import OwnerListingService

router = APIRouter(
    prefix="/properties",
    tags=["listings"],
    dependencies=[Depends(require_roles("PG_OWNER"))],
)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/{property_id}/listing", response_model=ApiResponse[OwnerListingOut])
def get_owner_listing(
    property_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[OwnerListingOut]:
    listing = OwnerListingService(db, identity).get_listing(property_id)
    return ApiResponse(success=True, message="Listing details fetched", data=listing)


@router.put("/{property_id}/listing", response_model=ApiResponse[OwnerListingOut])
def update_owner_listing(
    property_id: uuid.UUID,
    payload: ListingUpdate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[OwnerListingOut]:
    listing = OwnerListingService(db, identity).update_listing(
        property_id,
        payload,
        ip_address=_client_ip(request),
    )
    return ApiResponse(success=True, message="Listing updated", data=listing)


@router.patch("/{property_id}/listing/publish", response_model=ApiResponse[OwnerListingOut])
def publish_owner_listing(
    property_id: uuid.UUID,
    payload: ListingPublishRequest,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[OwnerListingOut]:
    listing = OwnerListingService(db, identity).set_publish_state(
        property_id,
        is_published=payload.is_published,
        ip_address=_client_ip(request),
    )
    msg = "Property published for public discovery" if payload.is_published else "Property unpublished"
    return ApiResponse(success=True, message=msg, data=listing)
