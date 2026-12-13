from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator

PropertyType = Literal["MENS", "WOMENS", "CO_LIVING"]
PropertyStatus = Literal["DRAFT", "ACTIVE", "ARCHIVED"]
RoomType = Literal["SINGLE", "DOUBLE", "TRIPLE", "SHARED"]


class PropertyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    property_type: PropertyType = "CO_LIVING"
    description: str | None = None
    address_line1: str = Field(min_length=2)
    address_line2: str | None = None
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    pincode: str = Field(min_length=4, max_length=15)
    latitude: Decimal | None = Field(default=None, ge=Decimal("-90"), le=Decimal("90"))
    longitude: Decimal | None = Field(default=None, ge=Decimal("-180"), le=Decimal("180"))
    amenities: list[str] = Field(default_factory=list)
    house_rules: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_coordinates(self) -> "PropertyCreate":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must both be provided or both omitted")
        return self


class PropertyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    property_type: PropertyType | None = None
    description: str | None = None
    address_line1: str | None = Field(default=None, min_length=2)
    address_line2: str | None = None
    city: str | None = Field(default=None, min_length=2, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=100)
    pincode: str | None = Field(default=None, min_length=4, max_length=15)
    latitude: Decimal | None = Field(default=None, ge=Decimal("-90"), le=Decimal("90"))
    longitude: Decimal | None = Field(default=None, ge=Decimal("-180"), le=Decimal("180"))
    amenities: list[str] | None = None
    house_rules: list[str] | None = None

    @model_validator(mode="after")
    def validate_coordinates(self) -> "PropertyUpdate":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must both be provided or both omitted")
        return self


class PropertyStatusUpdate(BaseModel):
    status: PropertyStatus


class BedCountSummary(BaseModel):
    total_beds: int = 0
    available_beds: int = 0
    reserved_beds: int = 0
    occupied_beds: int = 0
    maintenance_beds: int = 0


class PropertyImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    property_id: uuid.UUID
    image_url: str
    caption: str | None
    is_primary: bool
    display_order: int
    created_at: datetime


class PropertyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    name: str
    slug: str
    property_type: str
    status: str
    description: str | None
    address_line1: str
    address_line2: str | None
    city: str
    state: str
    pincode: str
    latitude: Decimal | None
    longitude: Decimal | None
    amenities: list[Any]
    house_rules: list[Any]
    is_active: bool
    bed_counts: BedCountSummary = Field(default_factory=BedCountSummary)
    images: list[PropertyImageOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class BuildingCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    code: str | None = Field(default=None, max_length=30)


class BuildingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    property_id: uuid.UUID
    name: str
    code: str | None
    is_active: bool
    created_at: datetime


class FloorCreate(BaseModel):
    floor_number: int
    name: str = Field(min_length=1, max_length=100)


class FloorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    property_id: uuid.UUID
    building_id: uuid.UUID
    floor_number: int
    name: str
    created_at: datetime


class RoomCreate(BaseModel):
    room_number: str = Field(min_length=1, max_length=50)
    room_type: RoomType = "SHARED"
    capacity: int = Field(gt=0, le=50)
    monthly_rent: Decimal = Field(ge=Decimal("0.00"))
    security_deposit: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    amenities: list[str] = Field(default_factory=list)


class RoomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    property_id: uuid.UUID
    floor_id: uuid.UUID
    room_number: str
    room_type: str
    capacity: int
    monthly_rent: Decimal
    security_deposit: Decimal
    amenities: list[Any]
    is_active: bool
    created_at: datetime


class BedCreate(BaseModel):
    bed_number: str = Field(min_length=1, max_length=50)
    monthly_rent: Decimal = Field(ge=Decimal("0.00"))


class BedPatch(BaseModel):
    monthly_rent: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    status: str | None = None


class BedOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    property_id: uuid.UUID
    room_id: uuid.UUID
    bed_number: str
    monthly_rent: Decimal
    status: str
    is_active: bool
    created_at: datetime


class AvailableBedOut(BaseModel):
    bed_id: uuid.UUID
    bed_number: str
    monthly_rent: Decimal
    bed_status: str
    room_id: uuid.UUID
    room_number: str
    room_type: str
    floor_id: uuid.UUID
    building_id: uuid.UUID
    property_id: uuid.UUID
    query_start_date: date
    query_end_date: date | None
