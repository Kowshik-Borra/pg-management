from math import ceil
from typing import Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class PaginationMeta(BaseModel):
    """Pagination metadata included in paginated ApiResponse envelopes."""

    page: int
    page_size: int
    total_items: int
    total_pages: int


class PaginationParams:
    """FastAPI query dependency for standardized pagination parameters."""

    def __init__(
        self,
        page: int = Query(default=1, ge=1, description="1-based page number"),
        page_size: int = Query(default=20, ge=1, le=100, description="Items per page (1-100)"),
    ) -> None:
        self.page = page
        self.page_size = page_size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    def to_meta(self, total_items: int) -> PaginationMeta:
        total_pages = ceil(total_items / self.page_size) if total_items > 0 else 0
        return PaginationMeta(
            page=self.page,
            page_size=self.page_size,
            total_items=total_items,
            total_pages=total_pages,
        )


class ApiResponse(BaseModel, Generic[T]):
    """Standard success response envelope: {success, message, data, meta}."""

    model_config = ConfigDict(from_attributes=True)

    success: bool = True
    message: str = "OK"
    data: T | None = None
    meta: PaginationMeta | dict[str, object] | None = None


class ErrorResponse(BaseModel):
    """Standard error response envelope: {success, message, error_code}."""

    success: bool = False
    message: str
    error_code: str


class HealthData(BaseModel):
    """Health check payload."""

    status: str
    database: str
