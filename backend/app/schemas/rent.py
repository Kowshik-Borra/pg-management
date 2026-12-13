from datetime import date, datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field

PaymentMethod = Literal["CASH", "UPI", "BANK_TRANSFER", "CARD", "OTHER"]
AdjustmentType = Literal["DISCOUNT", "EXTRA_CHARGE"]


class ManualInvoiceCreate(BaseModel):
    allocation_id: uuid.UUID
    billing_month: date
    due_date: date | None = None
    notes: str | None = None


class BulkInvoiceGenerateRequest(BaseModel):
    billing_month: date
    property_id: uuid.UUID | None = None
    due_day: int = Field(default=5, ge=1, le=28)


class PaymentCreate(BaseModel):
    invoice_id: uuid.UUID
    amount: Decimal = Field(gt=Decimal("0.00"))
    payment_method: PaymentMethod
    payment_reference: str | None = Field(default=None, max_length=100)
    paid_at: datetime | None = None


class PaymentRefundCreate(BaseModel):
    amount: Decimal = Field(gt=Decimal("0.00"))
    reason: str = Field(min_length=2, max_length=500)


class RentAdjustmentCreate(BaseModel):
    adjustment_type: AdjustmentType
    amount: Decimal = Field(gt=Decimal("0.00"))
    reason: str = Field(min_length=2, max_length=500)


class RentInvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    property_id: uuid.UUID
    tenant_id: uuid.UUID
    allocation_id: uuid.UUID
    invoice_number: str
    billing_month: date
    billing_period_start: date
    billing_period_end: date
    due_date: date
    amount_due: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    status: str
    notes: str | None
    created_at: datetime
    updated_at: datetime


class BulkInvoiceGenerateOut(BaseModel):
    billing_month: date
    generated_count: int
    skipped_count: int
    invoices: list[RentInvoiceOut]


class RentPaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    property_id: uuid.UUID
    tenant_id: uuid.UUID
    payment_reference: str
    receipt_number: str | None
    amount: Decimal
    allocated_amount: Decimal
    refunded_amount: Decimal
    payment_method: str
    status: str
    paid_at: datetime
    created_at: datetime


class PaymentRefundOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    tenant_id: uuid.UUID
    payment_id: uuid.UUID
    amount: Decimal
    reason: str
    status: str
    refunded_by: uuid.UUID | None
    refunded_at: datetime


class RentAdjustmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    tenant_id: uuid.UUID
    invoice_id: uuid.UUID
    adjustment_type: str
    amount: Decimal
    reason: str
    recorded_by: uuid.UUID | None
    created_at: datetime
