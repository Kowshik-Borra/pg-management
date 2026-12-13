from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1.endpoints.admin import router as admin_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.bookings import router as bookings_router
from app.api.v1.endpoints.complaints import router as complaints_router
from app.api.v1.endpoints.dashboard import router as dashboard_router
from app.api.v1.endpoints.deposits import router as deposits_router
from app.api.v1.endpoints.expenses import router as expenses_router
from app.api.v1.endpoints.food_menus import router as food_menus_router
from app.api.v1.endpoints.inquiries import router as inquiries_router
from app.api.v1.endpoints.listings import router as listings_router
from app.api.v1.endpoints.notifications import router as notifications_router
from app.api.v1.endpoints.properties import router as properties_router
from app.api.v1.endpoints.public import router as public_router
from app.api.v1.endpoints.rent import router as rent_router
from app.api.v1.endpoints.reports import router as reports_router
from app.api.v1.endpoints.tenants import router as tenants_router
from app.database.connection import get_db
from app.schemas.common import ApiResponse, HealthData

api_v1_router = APIRouter()


@api_v1_router.get("/health", response_model=ApiResponse[HealthData], tags=["system"])
def health_check(db: Session = Depends(get_db)) -> ApiResponse[HealthData]:
    """Verify FastAPI process and PostgreSQL database connectivity."""
    db_version = str(db.execute(text("SELECT version()")).scalar_one())
    return ApiResponse(
        success=True,
        message="Service is healthy",
        data=HealthData(status="ok", database=db_version),
    )


api_v1_router.include_router(auth_router)
api_v1_router.include_router(admin_router)
api_v1_router.include_router(dashboard_router)
api_v1_router.include_router(public_router)
api_v1_router.include_router(properties_router)
api_v1_router.include_router(listings_router)
api_v1_router.include_router(food_menus_router)
api_v1_router.include_router(tenants_router)
api_v1_router.include_router(bookings_router)
api_v1_router.include_router(inquiries_router)
api_v1_router.include_router(rent_router)
api_v1_router.include_router(reports_router)
api_v1_router.include_router(deposits_router)
api_v1_router.include_router(expenses_router)
api_v1_router.include_router(complaints_router)
api_v1_router.include_router(notifications_router)
