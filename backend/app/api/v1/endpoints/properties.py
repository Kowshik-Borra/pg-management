from datetime import date
from decimal import Decimal
import uuid

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, require_roles
from app.database.connection import get_db
from app.schemas.common import ApiResponse, PaginationParams
from app.schemas.properties import (
    AvailableBedOut,
    BedCreate,
    BedOut,
    BedPatch,
    BuildingCreate,
    BuildingOut,
    FloorCreate,
    FloorOut,
    PropertyCreate,
    PropertyImageOut,
    PropertyOut,
    PropertyStatusUpdate,
    PropertyUpdate,
    RoomCreate,
    RoomOut,
)
from app.services.properties_service import PropertyService

router = APIRouter(
    tags=["properties"],
    dependencies=[Depends(require_roles("PG_OWNER"))],
)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/properties", response_model=ApiResponse[PropertyOut], status_code=status.HTTP_201_CREATED)
def create_property(
    payload: PropertyCreate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[PropertyOut]:
    prop = PropertyService(db, identity).create_property(payload, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Property created", data=prop)


@router.get("/properties", response_model=ApiResponse[list[PropertyOut]])
def list_properties(
    pagination: PaginationParams = Depends(),
    q: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[PropertyOut]]:
    items, total = PropertyService(db, identity).list_properties(
        offset=pagination.offset,
        limit=pagination.page_size,
        q=q,
        status=status_filter,
    )
    return ApiResponse(
        success=True,
        message="Properties fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.get("/properties/{property_id}", response_model=ApiResponse[PropertyOut])
def get_property(
    property_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[PropertyOut]:
    prop = PropertyService(db, identity).get_property(property_id)
    return ApiResponse(success=True, message="Property fetched", data=prop)


@router.put("/properties/{property_id}", response_model=ApiResponse[PropertyOut])
def update_property(
    property_id: uuid.UUID,
    payload: PropertyUpdate,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[PropertyOut]:
    prop = PropertyService(db, identity).update_property(property_id, payload)
    return ApiResponse(success=True, message="Property updated", data=prop)


@router.patch("/properties/{property_id}/status", response_model=ApiResponse[PropertyOut])
def change_property_status(
    property_id: uuid.UUID,
    payload: PropertyStatusUpdate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[PropertyOut]:
    prop = PropertyService(db, identity).change_status(
        property_id,
        payload.status,
        ip_address=_client_ip(request),
    )
    return ApiResponse(success=True, message="Property status updated", data=prop)


@router.delete("/properties/{property_id}", response_model=ApiResponse[None])
def delete_property(
    property_id: uuid.UUID,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    PropertyService(db, identity).delete_property(property_id, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Property deleted", data=None)


@router.post("/properties/{property_id}/images", response_model=ApiResponse[PropertyImageOut], status_code=status.HTTP_201_CREATED)
def upload_property_image(
    property_id: uuid.UUID,
    file: UploadFile = File(...),
    caption: str | None = Form(default=None),
    is_primary: bool = Form(default=False),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[PropertyImageOut]:
    img = PropertyService(db, identity).upload_image(
        property_id,
        file=file,
        caption=caption,
        is_primary=is_primary,
    )
    return ApiResponse(success=True, message="Image uploaded", data=img)


@router.delete("/properties/{property_id}/images/{image_id}", response_model=ApiResponse[None])
def delete_property_image(
    property_id: uuid.UUID,
    image_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    PropertyService(db, identity).delete_image(property_id, image_id)
    return ApiResponse(success=True, message="Image deleted", data=None)


@router.post("/properties/{property_id}/buildings", response_model=ApiResponse[BuildingOut], status_code=status.HTTP_201_CREATED)
def create_building(
    property_id: uuid.UUID,
    payload: BuildingCreate,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[BuildingOut]:
    building = PropertyService(db, identity).create_building(property_id, payload)
    return ApiResponse(success=True, message="Building created", data=BuildingOut.model_validate(building))


@router.get("/properties/{property_id}/buildings", response_model=ApiResponse[list[BuildingOut]])
def list_buildings(
    property_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[BuildingOut]]:
    buildings = PropertyService(db, identity).list_buildings(property_id)
    return ApiResponse(
        success=True,
        message="Buildings fetched",
        data=[BuildingOut.model_validate(b) for b in buildings],
    )


@router.post("/buildings/{building_id}/floors", response_model=ApiResponse[FloorOut], status_code=status.HTTP_201_CREATED)
def create_floor(
    building_id: uuid.UUID,
    payload: FloorCreate,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[FloorOut]:
    floor = PropertyService(db, identity).create_floor(building_id, payload)
    return ApiResponse(success=True, message="Floor created", data=FloorOut.model_validate(floor))


@router.get("/buildings/{building_id}/floors", response_model=ApiResponse[list[FloorOut]])
def list_floors(
    building_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[FloorOut]]:
    floors = PropertyService(db, identity).list_floors(building_id)
    return ApiResponse(
        success=True,
        message="Floors fetched",
        data=[FloorOut.model_validate(f) for f in floors],
    )


@router.post("/floors/{floor_id}/rooms", response_model=ApiResponse[RoomOut], status_code=status.HTTP_201_CREATED)
def create_room(
    floor_id: uuid.UUID,
    payload: RoomCreate,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[RoomOut]:
    room = PropertyService(db, identity).create_room(floor_id, payload)
    return ApiResponse(success=True, message="Room created", data=RoomOut.model_validate(room))


@router.get("/properties/{property_id}/rooms", response_model=ApiResponse[list[RoomOut]])
def list_property_rooms(
    property_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[RoomOut]]:
    rooms = PropertyService(db, identity).list_property_rooms(property_id)
    return ApiResponse(
        success=True,
        message="Rooms fetched",
        data=[RoomOut.model_validate(r) for r in rooms],
    )


@router.post("/rooms/{room_id}/beds", response_model=ApiResponse[BedOut], status_code=status.HTTP_201_CREATED)
def create_bed(
    room_id: uuid.UUID,
    payload: BedCreate,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[BedOut]:
    bed = PropertyService(db, identity).create_bed(room_id, payload)
    return ApiResponse(success=True, message="Bed created", data=BedOut.model_validate(bed))


@router.get("/rooms/{room_id}/beds", response_model=ApiResponse[list[BedOut]])
def list_room_beds(
    room_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[BedOut]]:
    beds = PropertyService(db, identity).list_room_beds(room_id)
    return ApiResponse(
        success=True,
        message="Beds fetched",
        data=[BedOut.model_validate(b) for b in beds],
    )


@router.patch("/beds/{bed_id}", response_model=ApiResponse[BedOut])
def update_bed(
    bed_id: uuid.UUID,
    payload: BedPatch,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[BedOut]:
    bed = PropertyService(db, identity).update_bed(bed_id, payload, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Bed updated", data=BedOut.model_validate(bed))


@router.get("/properties/{property_id}/availability", response_model=ApiResponse[list[AvailableBedOut]])
def get_property_availability(
    property_id: uuid.UUID,
    start_date: date = Query(...),
    end_date: date | None = Query(default=None),
    room_type: str | None = Query(default=None),
    max_rent: Decimal | None = Query(default=None, ge=Decimal("0.00")),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[AvailableBedOut]]:
    beds = PropertyService(db, identity).get_availability(
        property_id,
        start_date=start_date,
        end_date=end_date,
        room_type=room_type,
        max_rent=max_rent,
    )
    return ApiResponse(success=True, message="Availability fetched", data=beds)
