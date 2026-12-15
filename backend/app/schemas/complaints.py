from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator

ComplaintCategory = Literal[
    "PLUMBING",
    "ELECTRICAL",
    "CLEANING",
    "FOOD",
    "WIFI",
    "SECURITY",
    "NOISE",
    "OTHER",
]
ComplaintPriority = Literal["LOW", "MEDIUM", "HIGH", "URGENT"]
ComplaintStatus = Literal["OPEN", "IN_PROGRESS", "RESOLVED", "CLOSED"]


class ComplaintStayOptionOut(BaseModel):
    property_id: uuid.UUID
    property_name: str
    owner_id: uuid.UUID
    tenant_id: uuid.UUID
    room_id: uuid.UUID | None = None
    room_number: str | None = None
    allocation_status: str


class ComplaintCreate(BaseModel):
    property_id: uuid.UUID | None = None
    category: ComplaintCategory
    priority: ComplaintPriority = "MEDIUM"
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=4000)


class ComplaintOwnerUpdate(BaseModel):
    status: ComplaintStatus | None = None
    comment: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def require_status_or_comment(self) -> "ComplaintOwnerUpdate":
        clean_comment = self.comment.strip() if self.comment else None
        self.comment = clean_comment
        if self.status is None and not clean_comment:
            raise ValueError("Provide a status update or response comment")
        return self


class ComplaintUpdateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    complaint_id: uuid.UUID
    updated_by: uuid.UUID | None = None
    updated_by_name: str | None = None
    old_status: str | None = None
    new_status: str
    comment: str | None = None
    created_at: datetime


class ComplaintOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_id: uuid.UUID
    property_id: uuid.UUID
    property_name: str | None = None
    tenant_id: uuid.UUID
    tenant_name: str | None = None
    room_id: uuid.UUID | None = None
    room_number: str | None = None
    category: str
    priority: str
    title: str
    description: str
    status: str
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    updates: list[ComplaintUpdateOut] = []
