import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, require_roles
from app.database.connection import get_db
from app.schemas.common import ApiResponse, PaginationParams
from app.schemas.inquiries import (
    InquiryClaimRequest,
    InquiryConvertBookingRequest,
    InquiryConvertOut,
    InquiryOut,
    InquiryStatusUpdate,
    UserInquiryOut,
)
from app.services.inquiries_service import OwnerInquiryService, UserInquiryService

router = APIRouter(prefix="/inquiries", tags=["inquiries"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


# --- Authenticated Tenant Self-Service Enquiries ---


@router.get("/me", response_model=ApiResponse[list[UserInquiryOut]])
def list_my_inquiries(
    pagination: PaginationParams = Depends(),
    status_filter: str | None = Query(default=None, alias="status"),
    identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[UserInquiryOut]]:
    items, total = UserInquiryService(db, identity).list_my_inquiries(
        offset=pagination.offset,
        limit=pagination.page_size,
        status=status_filter,
    )
    return ApiResponse(
        success=True,
        message="My enquiries fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.get("/me/{inquiry_id}", response_model=ApiResponse[UserInquiryOut])
def get_my_inquiry(
    inquiry_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
    db: Session = Depends(get_db),
) -> ApiResponse[UserInquiryOut]:
    inq = UserInquiryService(db, identity).get_my_inquiry(inquiry_id)
    return ApiResponse(success=True, message="Enquiry fetched", data=inq)


@router.post("/me/{inquiry_id}/withdraw", response_model=ApiResponse[UserInquiryOut])
def withdraw_my_inquiry(
    inquiry_id: uuid.UUID,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
    db: Session = Depends(get_db),
) -> ApiResponse[UserInquiryOut]:
    inq = UserInquiryService(db, identity).withdraw_my_inquiry(
        inquiry_id, ip_address=_client_ip(request)
    )
    return ApiResponse(success=True, message="Enquiry withdrawn", data=inq)


@router.post("/claim", response_model=ApiResponse[UserInquiryOut])
def claim_guest_inquiry(
    payload: InquiryClaimRequest,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
    db: Session = Depends(get_db),
) -> ApiResponse[UserInquiryOut]:
    inq = UserInquiryService(db, identity).claim_guest_inquiry(
        payload.claim_token, ip_address=_client_ip(request)
    )
    return ApiResponse(success=True, message="Enquiry linked to your account", data=inq)


# --- PG Owner Enquiry Management ---


@router.get("", response_model=ApiResponse[list[InquiryOut]])
def list_owner_inquiries(
    pagination: PaginationParams = Depends(),
    property_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[InquiryOut]]:
    items, total = OwnerInquiryService(db, identity).list_inquiries(
        offset=pagination.offset,
        limit=pagination.page_size,
        property_id=property_id,
        status=status_filter,
    )
    return ApiResponse(
        success=True,
        message="Booking enquiries fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.get("/{inquiry_id}", response_model=ApiResponse[InquiryOut])
def get_owner_inquiry(
    inquiry_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[InquiryOut]:
    inq = OwnerInquiryService(db, identity).get_inquiry(inquiry_id)
    return ApiResponse(success=True, message="Booking enquiry fetched", data=inq)


@router.patch("/{inquiry_id}", response_model=ApiResponse[InquiryOut])
def update_owner_inquiry_status(
    inquiry_id: uuid.UUID,
    payload: InquiryStatusUpdate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[InquiryOut]:
    inq = OwnerInquiryService(db, identity).update_status(
        inquiry_id,
        payload,
        ip_address=_client_ip(request),
    )
    return ApiResponse(success=True, message="Booking enquiry updated", data=inq)


@router.post("/{inquiry_id}/convert-booking", response_model=ApiResponse[InquiryConvertOut])
def convert_inquiry_to_booking(
    inquiry_id: uuid.UUID,
    payload: InquiryConvertBookingRequest,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[InquiryConvertOut]:
    out = OwnerInquiryService(db, identity).convert_to_booking(
        inquiry_id,
        payload,
        ip_address=_client_ip(request),
    )
    return ApiResponse(success=True, message="Enquiry converted to booking draft", data=out)
