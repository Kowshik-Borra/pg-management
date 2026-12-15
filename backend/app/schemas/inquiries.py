from datetime import date, datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.bookings import BookingOut

RoomTypePreference = Literal["SINGLE", "DOUBLE", "TRIPLE", "SHARED"]
OwnerInquiryStatus = Literal["CONTACTED", "APPROVED", "REJECTED"]


class PublicEnquiryCreate(BaseModel):
    visitor_name: str = Field(min_length=2, max_length=150)
    visitor_phone: str = Field(min_length=7, max_length=20)
    visitor_email: EmailStr | None = None
    preferred_move_in_date: date
    preferred_room_type: RoomTypePreference | None = None
    message: str | None = Field(default=None, max_length=1500)
    # Hidden anti-spam honeypot field; must remain blank for legitimate visitors.
    website: str | None = Field(default=None, max_length=200)


class PublicEnquiryOut(BaseModel):
    id: uuid.UUID
    property_slug: str
    property_name: str
    status: str
    linked_to_account: bool = False
    claim_token: str | None = None


class InquiryClaimRequest(BaseModel):
    claim_token: str = Field(min_length=16, max_length=256)


class UserInquiryOut(BaseModel):
    id: uuid.UUID
    property_id: uuid.UUID
    property_slug: str
    property_name: str
    property_city: str
    property_locality: str | None = None
    property_image_url: str | None = None
    preferred_move_in_date: date
    preferred_room_type: str | None = None
    message: str | None = None
    status: str
    owner_notes: str | None = None
    reviewed_at: datetime | None = None
    converted_booking_id: uuid.UUID | None = None
    claimed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class InquiryStatusUpdate(BaseModel):
    status: OwnerInquiryStatus
    owner_notes: str | None = Field(default=None, max_length=1500)


class InquiryConvertBookingRequest(BaseModel):
    preferred_bed_id: uuid.UUID | None = None
    requested_start_date: date | None = None
    requested_end_date: date | None = None
    agreed_monthly_rent: Decimal = Field(ge=Decimal("0.00"))
    agreed_deposit: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    notes: str | None = Field(default=None, max_length=1000)


class InquiryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    property_id: uuid.UUID
    user_id: uuid.UUID | None = None
    property_name: str | None = None
    visitor_name: str
    visitor_phone: str
    visitor_email: str | None
    preferred_move_in_date: date
    preferred_room_type: str | None
    message: str | None
    status: str
    owner_notes: str | None
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    converted_booking_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class InquiryConvertOut(BaseModel):
    inquiry: InquiryOut
    booking: BookingOut
    tenant_id: uuid.UUID
