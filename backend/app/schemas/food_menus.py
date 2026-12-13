from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.discovery import FoodAvailability

MealType = Literal["BREAKFAST", "LUNCH", "SNACKS", "DINNER"]
DietType = Literal["VEG", "NON_VEG", "VEG_AND_NON_VEG"]


class FoodMenuItemIn(BaseModel):
    day_of_week: int = Field(ge=1, le=7, description="1=Monday through 7=Sunday")
    meal_type: MealType
    item_description: str = Field(min_length=1, max_length=500)
    diet_type: DietType = "VEG"


class FoodMenuUpsert(BaseModel):
    notes: str | None = Field(default=None, max_length=1000)
    is_published: bool | None = None
    food_availability: FoodAvailability | None = None
    food_monthly_charge: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    items: list[FoodMenuItemIn] = Field(default_factory=list)


class FoodMenuPublishRequest(BaseModel):
    is_published: bool


class FoodMenuItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    day_of_week: int
    meal_type: str
    item_description: str
    diet_type: str


class OwnerFoodMenuOut(BaseModel):
    property_id: uuid.UUID
    property_name: str
    menu_id: uuid.UUID | None
    is_published: bool
    notes: str | None
    food_availability: str
    food_monthly_charge: Decimal
    items: list[FoodMenuItemOut] = Field(default_factory=list)


class PublicFoodMenuOut(BaseModel):
    property_slug: str
    property_name: str
    is_published: bool
    food_availability: str
    food_monthly_charge: Decimal
    notes: str | None
    items: list[FoodMenuItemOut] = Field(default_factory=list)
