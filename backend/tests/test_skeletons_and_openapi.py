from fastapi.testclient import TestClient

import app.schemas.bookings  # noqa: F401
import app.schemas.complaints  # noqa: F401
import app.schemas.deposits  # noqa: F401
import app.schemas.expenses  # noqa: F401
import app.schemas.notifications  # noqa: F401
import app.schemas.properties  # noqa: F401
import app.schemas.rent  # noqa: F401
import app.schemas.tenants  # noqa: F401
from app.services.bookings_service import BookingService  # noqa: F401
from app.services.complaints_service import ComplaintService  # noqa: F401
from app.services.deposits_service import DepositService  # noqa: F401
from app.services.expenses_service import ExpenseService  # noqa: F401
from app.services.notifications_service import NotificationService  # noqa: F401
from app.services.properties_service import PropertyService  # noqa: F401
from app.services.rent_service import RentService  # noqa: F401
from app.services.tenants_service import TenantService  # noqa: F401


def test_openapi_docs_and_all_phase3_paths_present(client: TestClient) -> None:
    docs_res = client.get("/docs")
    assert docs_res.status_code == 200

    schema_res = client.get("/openapi.json")
    assert schema_res.status_code == 200
    paths = set(schema_res.json()["paths"].keys())

    expected_paths = {
        "/api/v1/health",
        "/api/v1/auth/register",
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/logout",
        "/api/v1/auth/forgot-password",
        "/api/v1/auth/reset-password",
        "/api/v1/auth/tenant/activate",
        "/api/v1/auth/me",
        "/api/v1/admin/dashboard",
        "/api/v1/admin/owners",
        "/api/v1/admin/owners/{owner_id}",
        "/api/v1/admin/owners/{owner_id}/activate",
        "/api/v1/admin/owners/{owner_id}/suspend",
        "/api/v1/admin/users",
        "/api/v1/admin/audit-logs",
    }
    assert expected_paths.issubset(paths)
