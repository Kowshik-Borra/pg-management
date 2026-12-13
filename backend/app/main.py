from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_v1_router
from app.core.config import BACKEND_DIR, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import RequestIDMiddleware, configure_logging


def create_app() -> FastAPI:
    """Application factory creating and configuring the FastAPI instance."""
    settings = get_settings()
    configure_logging(settings.log_level)

    application = FastAPI(
        title=settings.app_name,
        version="0.3.0",
        description="PG Connect Multi-Tenant PG Management SaaS Platform",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.add_middleware(RequestIDMiddleware)

    register_exception_handlers(application)
    application.include_router(api_v1_router, prefix=settings.api_v1_prefix)

    upload_path = Path(settings.upload_dir)
    if not upload_path.is_absolute():
        upload_path = BACKEND_DIR / upload_path
    public_props_dir = upload_path / "properties"
    public_props_dir.mkdir(parents=True, exist_ok=True)
    # Expose only public property photos statically; private receipts stay behind authenticated APIs.
    application.mount("/uploads/properties", StaticFiles(directory=str(public_props_dir)), name="uploads-properties")

    return application


app = create_app()
