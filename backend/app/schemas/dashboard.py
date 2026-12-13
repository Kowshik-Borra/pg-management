from datetime import date, datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel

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


class TenantDashboardOut(BaseModel):
    current_stay: StaySummaryOut | None
    next_due_invoice: RentInvoiceOut | None
    recent_payments: list[RentPaymentOut]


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
