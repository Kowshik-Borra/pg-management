import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, require_roles
from app.database.connection import get_db
from app.schemas.bookings import (
    AllocationCheckOutRequest,
    AllocationOut,
    BookingApproveOut,
    BookingApproveRequest,
    BookingCancelRequest,
    BookingCreate,
    BookingOut,
)
from app.schemas.common import ApiResponse, PaginationParams
from app.services.bookings_service import BookingService

router = APIRouter(tags=["bookings"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/bookings", response_model=ApiResponse[BookingOut], status_code=status.HTTP_201_CREATED)
def create_booking(
    payload: BookingCreate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[BookingOut]:
    booking = BookingService(db, identity).create_booking(payload, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Booking created", data=booking)


@router.get("/bookings", response_model=ApiResponse[list[BookingOut]])
def list_bookings(
    pagination: PaginationParams = Depends(),
    property_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[BookingOut]]:
    items, total = BookingService(db, identity).list_bookings(
        offset=pagination.offset,
        limit=pagination.page_size,
        property_id=property_id,
        status=status_filter,
    )
    return ApiResponse(
        success=True,
        message="Bookings fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.get("/bookings/me", response_model=ApiResponse[list[BookingOut]])
def list_my_bookings(
    identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[BookingOut]]:
    items = BookingService(db, identity).list_my_bookings_as_tenant()
    return ApiResponse(success=True, message="My bookings fetched", data=items)


@router.patch("/bookings/{booking_id}/approve", response_model=ApiResponse[BookingApproveOut])
def approve_booking(
    booking_id: uuid.UUID,
    request: Request,
    payload: BookingApproveRequest | None = None,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[BookingApproveOut]:
    result = BookingService(db, identity).approve_booking(
        booking_id,
        payload,
        ip_address=_client_ip(request),
    )
    return ApiResponse(success=True, message="Booking confirmed and bed reserved", data=result)


@router.patch("/bookings/{booking_id}/cancel", response_model=ApiResponse[BookingOut])
def cancel_booking(
    booking_id: uuid.UUID,
    request: Request,
    payload: BookingCancelRequest | None = None,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[BookingOut]:
    reason = payload.reason if payload else None
    booking = BookingService(db, identity).cancel_booking(
        booking_id,
        reason=reason,
        ip_address=_client_ip(request),
    )
    return ApiResponse(success=True, message="Booking cancelled", data=booking)


@router.get("/allocations", response_model=ApiResponse[list[AllocationOut]])
def list_allocations(
    pagination: PaginationParams = Depends(),
    property_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[AllocationOut]]:
    items, total = BookingService(db, identity).list_allocations(
        offset=pagination.offset,
        limit=pagination.page_size,
        property_id=property_id,
        status=status_filter,
    )
    return ApiResponse(
        success=True,
        message="Allocations fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.post("/allocations/{allocation_id}/check-in", response_model=ApiResponse[AllocationOut])
def check_in_allocation(
    allocation_id: uuid.UUID,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[AllocationOut]:
    alloc = BookingService(db, identity).check_in(allocation_id, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Tenant checked in; stay is now ACTIVE", data=alloc)


@router.post("/allocations/{allocation_id}/check-out", response_model=ApiResponse[AllocationOut])
def check_out_allocation(
    allocation_id: uuid.UUID,
    request: Request,
    payload: AllocationCheckOutRequest | None = None,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[AllocationOut]:
    alloc = BookingService(db, identity).check_out(
        allocation_id,
        payload,
        ip_address=_client_ip(request),
    )
    return ApiResponse(success=True, message="Tenant checked out; allocation CLOSED", data=alloc)
