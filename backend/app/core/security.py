from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Any
import uuid

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError

_password_hasher = PasswordHash.recommended()


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plain-text password against a stored Argon2id hash."""
    return _password_hasher.verify(plain_password, password_hash)


def generate_opaque_token() -> str:
    """Generate a cryptographically random URL-safe token for refresh/reset flows."""
    return secrets.token_urlsafe(48)


def hash_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest of an opaque token for safe DB storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: uuid.UUID,
    role: str,
    owner_id: uuid.UUID | None = None,
    tenant_id: uuid.UUID | None = None,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Create a signed short-lived JWT access token and return (token, expires_in_seconds)."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    delta = expires_delta if expires_delta is not None else timedelta(minutes=settings.access_token_expire_minutes)
    exp = now + delta

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "owner_id": str(owner_id) if owner_id else None,
        "tenant_id": str(tenant_id) if tenant_id else None,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, max(1, int(delta.total_seconds()))


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token, raising UnauthorizedError on failure."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "role", "exp", "iat", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Access token has expired", error_code="TOKEN_EXPIRED") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Invalid access token", error_code="INVALID_TOKEN") from exc

    if payload.get("type") != "access":
        raise UnauthorizedError("Invalid token type", error_code="INVALID_TOKEN")

    return payload
