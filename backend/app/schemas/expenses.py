from datetime import date, datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field

ExpenseCategory = Literal["ELECTRICITY", "WATER", "MAINTENANCE", "SALARY", "FOOD", "OTHER"]


class ExpenseCreate(BaseModel):
    property_id: uuid.UUID
    category: ExpenseCategory
    amount: Decimal = Field(gt=Decimal("0.00"))
    expense_date: date
    vendor_name: str | None = Field(default=None, max_length=150)
    description: str | None = None


class ExpenseUpdate(BaseModel):
    category: ExpenseCategory | None = None
    amount: Decimal | None = Field(default=None, gt=Decimal("0.00"))
    expense_date: date | None = None
    vendor_name: str | None = Field(default=None, max_length=150)
    description: str | None = None


class ExpenseVoidRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=500)


class ExpenseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    property_id: uuid.UUID
    category: str
    amount: Decimal
    expense_date: date
    vendor_name: str | None
    description: str | None
    receipt_url: str | None
    is_voided: bool
    voided_at: datetime | None
    void_reason: str | None
    created_at: datetime
    updated_at: datetime
