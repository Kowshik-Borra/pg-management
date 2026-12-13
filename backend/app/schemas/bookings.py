from datetime import date, datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BookingCreate(BaseModel):
    property_id: uuid.UUID
    tenant_id: uuid.UUID
    preferred_room_id: uuid.UUID | None = None
    preferred_bed_id: uuid.UUID | None = None
    requested_start_date: date
    requested_end_date: date | None = None
    agreed_monthly_rent: Decimal = Field(ge=Decimal("0.00"))
    agreed_deposit: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    notes: str | None = None

    @model_validator(mode="after")
    def validate_dates(self) -> "BookingCreate":
        if self.requested_end_date is not None and self.requested_end_date <= self.requested_start_date:
            raise ValueError("requested_end_date must be after requested_start_date")
        return self


class BookingApproveRequest(BaseModel):
    bed_id: uuid.UUID | None = None


class BookingCancelRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class AllocationCheckOutRequest(BaseModel):
    end_date: date | None = None
    bed_status: Literal["AVAILABLE", "MAINTENANCE"] = "AVAILABLE"


class BookingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    property_id: uuid.UUID
    tenant_id: uuid.UUID
    preferred_room_id: uuid.UUID | None
    preferred_bed_id: uuid.UUID | None
    requested_start_date: date
    requested_end_date: date | None
    agreed_monthly_rent: Decimal
    agreed_deposit: Decimal
    status: str
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class AllocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    property_id: uuid.UUID
    tenant_id: uuid.UUID
    bed_id: uuid.UUID
    booking_id: uuid.UUID | None
    start_date: date
    end_date: date | None
    monthly_rent: Decimal
    status: str
    checked_in_at: datetime | None
    checked_in_by: uuid.UUID | None
    checked_out_at: datetime | None
    checked_out_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class BookingApproveOut(BaseModel):
    booking: BookingOut
    allocation: AllocationOut
