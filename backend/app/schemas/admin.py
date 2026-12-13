from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, ConfigDict, Field


class DashboardStatsOut(BaseModel):
    total_owners: int
    pending_owners: int
    approved_owners: int
    suspended_owners: int
    total_properties: int
    total_tenants: int
    active_allocations: int
    total_users: int


class OwnerSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    business_name: str
    city: str | None
    state: str | None
    approval_status: str
    user_status: str
    approved_at: datetime | None
    rejection_reason: str | None
    created_at: datetime


class OwnerStatusActionRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    role: str
    status: str
    is_active: bool
    is_verified: bool
    last_login_at: datetime | None
    created_at: datetime


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    actor_role: str | None
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    old_values: dict[str, Any] | None
    new_values: dict[str, Any] | None
    ip_address: str | None
    created_at: datetime
