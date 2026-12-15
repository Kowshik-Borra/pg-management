import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, require_roles
from app.database.connection import get_db
from app.schemas.common import ApiResponse, PaginationParams
from app.schemas.complaints import (
    ComplaintCreate,
    ComplaintOut,
    ComplaintOwnerUpdate,
    ComplaintStayOptionOut,
)
from app.services.complaints_service import ComplaintService

router = APIRouter(prefix="/complaints", tags=["complaints"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/stay-options", response_model=ApiResponse[list[ComplaintStayOptionOut]])
def list_complaint_stay_options(
    identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[ComplaintStayOptionOut]]:
    """List the tenant's active/reserved stays eligible for filing complaints."""
    options = ComplaintService(db, identity).list_my_stay_options()
    return ApiResponse(success=True, message="Stay options fetched", data=options)


@router.get("/me", response_model=ApiResponse[list[ComplaintOut]])
def list_my_complaints(
    pagination: PaginationParams = Depends(),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[ComplaintOut]]:
    items, total = ComplaintService(db, identity).list_my_complaints(
        status=status_filter,
        priority=priority,
        offset=pagination.offset,
        limit=pagination.page_size,
    )
    return ApiResponse(
        success=True,
        message="My complaints fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.get("/me/{complaint_id}", response_model=ApiResponse[ComplaintOut])
def get_my_complaint(
    complaint_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
    db: Session = Depends(get_db),
) -> ApiResponse[ComplaintOut]:
    item = ComplaintService(db, identity).get_my_complaint(complaint_id)
    return ApiResponse(success=True, message="Complaint fetched", data=item)


@router.post("", response_model=ApiResponse[ComplaintOut], status_code=status.HTTP_201_CREATED)
def submit_complaint(
    payload: ComplaintCreate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
    db: Session = Depends(get_db),
) -> ApiResponse[ComplaintOut]:
    item = ComplaintService(db, identity).create_complaint_as_tenant(
        payload,
        ip_address=_client_ip(request),
    )
    return ApiResponse(success=True, message="Complaint submitted", data=item)


@router.get("", response_model=ApiResponse[list[ComplaintOut]])
def list_owner_complaints(
    pagination: PaginationParams = Depends(),
    property_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    category: str | None = Query(default=None),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[ComplaintOut]]:
    items, total = ComplaintService(db, identity).list_owner_complaints(
        property_id=property_id,
        status=status_filter,
        priority=priority,
        category=category,
        offset=pagination.offset,
        limit=pagination.page_size,
    )
    return ApiResponse(
        success=True,
        message="Complaints fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.get("/{complaint_id}", response_model=ApiResponse[ComplaintOut])
def get_owner_complaint(
    complaint_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[ComplaintOut]:
    item = ComplaintService(db, identity).get_owner_complaint(complaint_id)
    return ApiResponse(success=True, message="Complaint fetched", data=item)


@router.patch("/{complaint_id}", response_model=ApiResponse[ComplaintOut])
def update_owner_complaint(
    complaint_id: uuid.UUID,
    payload: ComplaintOwnerUpdate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[ComplaintOut]:
    item = ComplaintService(db, identity).update_owner_complaint(
        complaint_id,
        payload,
        ip_address=_client_ip(request),
    )
    return ApiResponse(success=True, message="Complaint updated", data=item)
