from datetime import datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, ConfigDict, Field


class DepositCreate(BaseModel):
    allocation_id: uuid.UUID
    agreed_amount: Decimal = Field(ge=Decimal("0.00"))
    collected_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    reference_number: str | None = Field(default=None, max_length=100)
    notes: str | None = None


class DepositDeductionCreate(BaseModel):
    amount: Decimal = Field(gt=Decimal("0.00"))
    reason: str = Field(min_length=2, max_length=500)


class DepositRefundCreate(BaseModel):
    amount: Decimal = Field(gt=Decimal("0.00"))
    reason: str = Field(min_length=2, max_length=500)
    override_active_stay: bool = False
    reference_number: str | None = Field(default=None, max_length=100)


class DepositTransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    deposit_id: uuid.UUID
    txn_type: str
    amount: Decimal
    reference_number: str | None
    notes: str | None
    occurred_at: datetime
    created_at: datetime


class DepositOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    property_id: uuid.UUID
    tenant_id: uuid.UUID
    allocation_id: uuid.UUID
    agreed_amount: Decimal
    current_balance: Decimal
    status: str
    created_at: datetime
    updated_at: datetime
