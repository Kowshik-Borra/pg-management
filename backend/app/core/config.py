from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from backend/.env and environment variables."""

    app_env: str = "development"
    app_name: str = "PG Connect API"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    db_echo: bool = False

    # Runtime URL uses the non-superuser role so PostgreSQL RLS is enforced.
    database_url: str
    # Migration URL uses the schema-owner role for Alembic DDL changes.
    migration_database_url: str | None = None

    # Dedicated PostgreSQL test database URLs.
    test_database_url: str | None = None
    test_migration_database_url: str | None = None

    # JWT & Authentication
    jwt_secret_key: str = Field(..., min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=15, ge=1)
    refresh_token_expire_days: int = Field(default=7, ge=1)
    reset_token_expire_minutes: int = Field(default=30, ge=1)
    owner_approval_required: bool = True

    # CORS & Rate Limiting
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000", "http://localhost:5173"])
    login_rate_limit_per_minute: int = Field(default=10, ge=1)
    password_reset_rate_limit_per_minute: int = Field(default=5, ge=1)
    enquiry_rate_limit_per_minute: int = Field(default=5, ge=1)
    email_rate_limit_per_minute: int = Field(default=5, ge=1)
    redis_url: str | None = None

    # Email Delivery
    email_provider: str = "memory"  # memory | console | smtp
    email_from: str = "no-reply@pgconnect.local"
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = True
    frontend_base_url: str = "http://localhost:5173"
    email_verification_expire_hours: int = Field(default=24, ge=1)

    # Uploads
    upload_dir: str = "uploads"
    max_upload_size_mb: int = Field(default=5, ge=1, le=25)

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
