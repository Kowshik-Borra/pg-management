from datetime import date, datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field

FoodAvailability = Literal["INCLUDED", "OPTIONAL", "NOT_AVAILABLE"]
AmenityCategory = Literal["GENERAL", "ROOM", "SECURITY", "DINING", "CONNECTIVITY", "OTHER"]
PropertyTypeFilter = Literal["MENS", "WOMENS", "CO_LIVING"]
RoomTypeFilter = Literal["SINGLE", "DOUBLE", "TRIPLE", "SHARED"]


class AmenityItemIn(BaseModel):
    code: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    label: str = Field(min_length=2, max_length=120)
    category: AmenityCategory = "GENERAL"


class AmenityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    label: str
    category: str


class ListingUpdate(BaseModel):
    tagline: str | None = Field(default=None, max_length=250)
    locality: str | None = Field(default=None, max_length=150)
    food_availability: FoodAvailability = "NOT_AVAILABLE"
    food_monthly_charge: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    amenities: list[AmenityItemIn] | None = None


class ListingPublishRequest(BaseModel):
    is_published: bool


class OwnerListingOut(BaseModel):
    property_id: uuid.UUID
    property_name: str
    property_status: str
    is_published: bool
    published_at: datetime | None
    tagline: str | None
    locality: str | None
    food_availability: str
    food_monthly_charge: Decimal
    amenities: list[AmenityOut] = Field(default_factory=list)


class PublicImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    image_url: str
    caption: str | None
    is_primary: bool


class PublicSharingOptionOut(BaseModel):
    room_type: str
    room_count: int
    total_beds: int
    available_beds: int
    min_monthly_rent: Decimal | None
    max_monthly_rent: Decimal | None
    min_security_deposit: Decimal | None


class PublicPropertyCardOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    property_type: str
    city: str
    locality: str | None
    state: str
    pincode: str
    tagline: str | None
    primary_image_url: str | None
    min_monthly_rent: Decimal | None
    max_monthly_rent: Decimal | None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    available_beds: int
    total_beds: int
    sharing_types: list[str] = Field(default_factory=list)
    food_availability: str
    food_monthly_charge: Decimal
    amenities: list[AmenityOut] = Field(default_factory=list)
    published_at: datetime | None


class PublicPropertyDetailOut(BaseModel):
    id: uuid.UUID
    slug: str
    name: str
    property_type: str
    description: str | None
    tagline: str | None
    address_line1: str
    address_line2: str | None
    locality: str | None
    city: str
    state: str
    pincode: str
    latitude: Decimal | None
    longitude: Decimal | None
    min_monthly_rent: Decimal | None
    max_monthly_rent: Decimal | None
    available_beds: int
    total_beds: int
    food_availability: str
    food_monthly_charge: Decimal
    house_rules: list[str] = Field(default_factory=list)
    images: list[PublicImageOut] = Field(default_factory=list)
    amenities: list[AmenityOut] = Field(default_factory=list)
    sharing_options: list[PublicSharingOptionOut] = Field(default_factory=list)
    query_move_in_date: date
    query_end_date: date | None
    published_at: datetime | None
