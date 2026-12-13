from datetime import date
import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, require_roles
from app.database.connection import get_db
from app.schemas.common import ApiResponse, PaginationParams
from app.schemas.rent import (
    BulkInvoiceGenerateOut,
    BulkInvoiceGenerateRequest,
    ManualInvoiceCreate,
    PaymentCreate,
    PaymentRefundCreate,
    PaymentRefundOut,
    RentAdjustmentCreate,
    RentInvoiceOut,
    RentPaymentOut,
)
from app.services.rent_service import RentService

router = APIRouter(tags=["rent"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/rent/invoices", response_model=ApiResponse[RentInvoiceOut], status_code=status.HTTP_201_CREATED)
def create_invoice(
    payload: ManualInvoiceCreate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[RentInvoiceOut]:
    inv = RentService(db, identity).create_manual_invoice(payload, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Invoice created", data=inv)


@router.post("/rent/invoices/generate", response_model=ApiResponse[BulkInvoiceGenerateOut])
def generate_monthly_invoices(
    payload: BulkInvoiceGenerateRequest,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[BulkInvoiceGenerateOut]:
    res = RentService(db, identity).generate_monthly_invoices(payload, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Monthly invoices processed", data=res)


@router.get("/rent/invoices", response_model=ApiResponse[list[RentInvoiceOut]])
def list_invoices(
    pagination: PaginationParams = Depends(),
    property_id: uuid.UUID | None = Query(default=None),
    tenant_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[RentInvoiceOut]]:
    items, total = RentService(db, identity).list_invoices(
        offset=pagination.offset,
        limit=pagination.page_size,
        property_id=property_id,
        tenant_id=tenant_id,
        status=status_filter,
    )
    return ApiResponse(
        success=True,
        message="Invoices fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.get("/rent/invoices/{invoice_id}", response_model=ApiResponse[RentInvoiceOut])
def get_invoice(
    invoice_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[RentInvoiceOut]:
    inv = RentService(db, identity).get_invoice(invoice_id)
    return ApiResponse(success=True, message="Invoice fetched", data=inv)


@router.post("/rent/invoices/{invoice_id}/adjustments", response_model=ApiResponse[RentInvoiceOut])
def adjust_invoice(
    invoice_id: uuid.UUID,
    payload: RentAdjustmentCreate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[RentInvoiceOut]:
    inv = RentService(db, identity).adjust_invoice(invoice_id, payload, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Invoice adjusted", data=inv)


@router.post("/rent/payments", response_model=ApiResponse[RentPaymentOut], status_code=status.HTTP_201_CREATED)
def record_payment(
    payload: PaymentCreate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[RentPaymentOut]:
    payment = RentService(db, identity).record_payment(payload, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Payment recorded", data=payment)


@router.get("/rent/payments", response_model=ApiResponse[list[RentPaymentOut]])
def list_payments(
    pagination: PaginationParams = Depends(),
    property_id: uuid.UUID | None = Query(default=None),
    tenant_id: uuid.UUID | None = Query(default=None),
    payment_method: str | None = Query(default=None),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[RentPaymentOut]]:
    items, total = RentService(db, identity).list_payments(
        offset=pagination.offset,
        limit=pagination.page_size,
        property_id=property_id,
        tenant_id=tenant_id,
        payment_method=payment_method,
    )
    return ApiResponse(
        success=True,
        message="Payments fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.post("/rent/payments/{payment_id}/refunds", response_model=ApiResponse[PaymentRefundOut], status_code=status.HTTP_201_CREATED)
def refund_payment(
    payment_id: uuid.UUID,
    payload: PaymentRefundCreate,
    request: Request,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[PaymentRefundOut]:
    refund = RentService(db, identity).refund_payment(payment_id, payload, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Payment refund recorded", data=refund)


@router.get("/rent/payments/{payment_id}/receipt")
def download_payment_receipt(
    payment_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER", "TENANT")),
    db: Session = Depends(get_db),
) -> Response:
    filename, pdf_bytes = RentService(db, identity).get_receipt_pdf(payment_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/rent/overdue", response_model=ApiResponse[list[RentInvoiceOut]])
def list_overdue_invoices(
    pagination: PaginationParams = Depends(),
    as_of_date: date | None = Query(default=None),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[RentInvoiceOut]]:
    items, total = RentService(db, identity).list_overdue(
        offset=pagination.offset,
        limit=pagination.page_size,
        as_of_date=as_of_date,
    )
    return ApiResponse(
        success=True,
        message="Overdue invoices fetched",
        data=items,
        meta=pagination.to_meta(total),
    )


@router.post("/rent/overdue/mark", response_model=ApiResponse[dict[str, int]])
def mark_overdue_invoices(
    as_of_date: date | None = Query(default=None),
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[dict[str, int]]:
    count = RentService(db, identity).mark_overdue_invoices(as_of_date=as_of_date)
    return ApiResponse(success=True, message="Overdue invoices updated", data={"updated_count": count})


@router.get("/tenants/{tenant_id}/rent-receipts", response_model=ApiResponse[list[RentPaymentOut]])
def list_tenant_rent_receipts(
    tenant_id: uuid.UUID,
    identity: AuthenticatedIdentity = Depends(require_roles("PG_OWNER")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[RentPaymentOut]]:
    items = RentService(db, identity).list_tenant_receipts_for_owner(tenant_id)
    return ApiResponse(success=True, message="Tenant receipts fetched", data=items)


@router.get("/rent/my-invoices", response_model=ApiResponse[list[RentInvoiceOut]])
def list_my_invoices(
    identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[RentInvoiceOut]]:
    items = RentService(db, identity).list_my_invoices_as_tenant()
    return ApiResponse(success=True, message="My invoices fetched", data=items)


@router.get("/rent/my-payments", response_model=ApiResponse[list[RentPaymentOut]])
def list_my_payments(
    identity: AuthenticatedIdentity = Depends(require_roles("TENANT")),
    db: Session = Depends(get_db),
) -> ApiResponse[list[RentPaymentOut]]:
    items = RentService(db, identity).list_my_payments_as_tenant()
    return ApiResponse(success=True, message="My payments fetched", data=items)
