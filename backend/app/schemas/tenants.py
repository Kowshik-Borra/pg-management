from datetime import date, datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field

TenantStatus = Literal["PROSPECT", "ACTIVE", "FORMER", "BLACKLISTED"]


class TenantCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str = Field(min_length=7, max_length=20)
    emergency_contact_name: str | None = Field(default=None, max_length=150)
    emergency_contact_phone: str | None = Field(default=None, max_length=20)
    id_proof_type: str | None = Field(default=None, max_length=50)
    id_proof_last4: str | None = Field(default=None, pattern=r"^[A-Za-z0-9]{4}$")
    id_proof_doc_ref: str | None = None
    date_of_birth: date | None = None
    occupation: str | None = Field(default=None, max_length=120)
    permanent_address: str | None = None


class TenantUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, min_length=7, max_length=20)
    emergency_contact_name: str | None = Field(default=None, max_length=150)
    emergency_contact_phone: str | None = Field(default=None, max_length=20)
    id_proof_type: str | None = Field(default=None, max_length=50)
    id_proof_last4: str | None = Field(default=None, pattern=r"^[A-Za-z0-9]{4}$")
    id_proof_doc_ref: str | None = None
    date_of_birth: date | None = None
    occupation: str | None = Field(default=None, max_length=120)
    permanent_address: str | None = None
    status: TenantStatus | None = None


class TenantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    user_id: uuid.UUID | None
    full_name: str
    email: str | None
    phone: str
    emergency_contact_name: str | None
    emergency_contact_phone: str | None
    id_proof_type: str | None
    id_proof_last4: str | None
    id_proof_doc_ref: str | None
    date_of_birth: date | None
    occupation: str | None
    permanent_address: str | None
    status: str
    activation_required: bool = False
    activation_token: str | None = None
    activation_path: str | None = None
    created_at: datetime
    updated_at: datetime


class TenantActivationInviteOut(BaseModel):
    tenant_id: uuid.UUID
    email: str
    activation_token: str | None = None
    activation_path: str | None = None


class StaySummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    allocation_id: uuid.UUID
    property_id: uuid.UUID
    property_name: str
    room_id: uuid.UUID
    room_number: str
    bed_id: uuid.UUID
    bed_number: str
    booking_id: uuid.UUID | None
    start_date: date
    end_date: date | None
    monthly_rent: Decimal
    status: str
    checked_in_at: datetime | None
    checked_out_at: datetime | None
