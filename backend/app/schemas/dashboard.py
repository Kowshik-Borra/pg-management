from datetime import date, datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, Field

from app.schemas.rent import RentInvoiceOut, RentPaymentOut
from app.schemas.tenants import StaySummaryOut


class OwnerDashboardOut(BaseModel):
    total_properties: int
    active_properties: int
    total_rooms: int
    total_beds: int
    available_beds: int
    reserved_beds: int
    occupied_beds: int
    maintenance_beds: int
    occupancy_percentage: Decimal
    monthly_income: Decimal
    pending_rent: Decimal
    monthly_expenses: Decimal
    net_operating_income: Decimal
    total_tenants: int
    active_tenants: int


TenantOnboardingState = Literal["NOT_LINKED", "ENQUIRY_PENDING", "STAY_ACTIVE", "STAY_COMPLETED"]


class TenantDashboardOut(BaseModel):
    onboarding_state: TenantOnboardingState = "NOT_LINKED"
    has_tenant_profile: bool = False
    current_stay: StaySummaryOut | None = None
    next_due_invoice: RentInvoiceOut | None = None
    recent_payments: list[RentPaymentOut] = Field(default_factory=list)


class AdminDashboardOut(BaseModel):
    total_owners: int
    pending_owners: int
    approved_owners: int
    suspended_owners: int
    active_properties: int
    platform_tenants: int
    new_registrations_30d: int
    suspended_accounts: int


class AdminPropertyOut(BaseModel):
    id: uuid.UUID
    owner_id: uuid.UUID
    business_name: str
    name: str
    property_type: str
    status: str
    city: str
    state: str
    created_at: datetime
