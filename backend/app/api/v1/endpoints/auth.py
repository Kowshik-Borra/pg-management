from fastapi import APIRouter, Cookie, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthenticatedIdentity, get_current_user
from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.core.rate_limit import rate_limit_dependency
from app.database.connection import get_db
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    OwnerRegisterOut,
    OwnerRegisterRequest,
    RefreshTokenRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    SessionStatusOut,
    TenantActivateRequest,
    TenantRegisterRequest,
    TokenPairOut,
    UserOut,
    VerifyEmailRequest,
)
from app.schemas.common import ApiResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])

_login_rate_limit = rate_limit_dependency(
    scope="auth_login",
    limit_getter=lambda: get_settings().login_rate_limit_per_minute,
)
_password_reset_rate_limit = rate_limit_dependency(
    scope="auth_password_reset",
    limit_getter=lambda: get_settings().password_reset_rate_limit_per_minute,
)
_email_rate_limit = rate_limit_dependency(
    scope="auth_email",
    limit_getter=lambda: get_settings().email_rate_limit_per_minute,
)


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


_REFRESH_COOKIE_NAME = "pgc_refresh_token"


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=_REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=(settings.app_env == "production"),
        max_age=settings.refresh_token_expire_days * 86400,
        path=f"{settings.api_v1_prefix}/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=_REFRESH_COOKIE_NAME,
        path=f"{settings.api_v1_prefix}/auth",
        samesite="lax",
    )


@router.post(
    "/register",
    response_model=ApiResponse[OwnerRegisterOut],
    status_code=status.HTTP_201_CREATED,
)
def register_owner(
    payload: OwnerRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ApiResponse[OwnerRegisterOut]:
    """Register a new PG_OWNER account (PENDING when admin approval is enabled)."""
    result = AuthService(db).register_owner(payload, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Owner registration submitted", data=result)


@router.post(
    "/register-tenant",
    response_model=ApiResponse[TokenPairOut],
    status_code=status.HTTP_201_CREATED,
)
def register_tenant(
    payload: TenantRegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> ApiResponse[TokenPairOut]:
    """Register an active tenant user account with email and password."""
    pair = AuthService(db).register_tenant(
        payload,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    _set_refresh_cookie(response, pair.refresh_token)
    return ApiResponse(success=True, message="Tenant registration successful", data=pair)


@router.get("/session", response_model=ApiResponse[SessionStatusOut])
def check_session_cookie(
    pgc_refresh_token: str | None = Cookie(default=None),
) -> ApiResponse[SessionStatusOut]:
    """Lightweight check indicating whether a refresh session cookie is present."""
    return ApiResponse(
        success=True,
        message="Session status checked",
        data=SessionStatusOut(has_session=bool(pgc_refresh_token)),
    )


@router.post(
    "/login",
    response_model=ApiResponse[TokenPairOut],
    dependencies=[Depends(_login_rate_limit)],
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> ApiResponse[TokenPairOut]:
    """Authenticate any active user and issue short-lived access + rotating refresh tokens."""
    pair = AuthService(db).login(
        payload,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    _set_refresh_cookie(response, pair.refresh_token)
    return ApiResponse(success=True, message="Login successful", data=pair)


@router.post("/refresh", response_model=ApiResponse[TokenPairOut])
def refresh_tokens(
    request: Request,
    response: Response,
    payload: RefreshTokenRequest | None = None,
    pgc_refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> ApiResponse[TokenPairOut]:
    """Rotate a valid refresh token (body or HttpOnly cookie) and issue a fresh token pair."""
    raw_token = (payload.refresh_token if payload else None) or pgc_refresh_token
    if not raw_token:
        raise UnauthorizedError("Missing refresh token", error_code="MISSING_REFRESH_TOKEN")
    pair = AuthService(db).refresh_tokens(
        raw_token,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    _set_refresh_cookie(response, pair.refresh_token)
    return ApiResponse(success=True, message="Tokens refreshed", data=pair)


@router.post("/logout", response_model=ApiResponse[None])
def logout(
    request: Request,
    response: Response,
    payload: LogoutRequest | None = None,
    pgc_refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    """Revoke the provided refresh token (body or HttpOnly cookie) and clear cookie."""
    raw_token = (payload.refresh_token if payload else None) or pgc_refresh_token
    if raw_token:
        AuthService(db).logout(raw_token, ip_address=_client_ip(request))
    _clear_refresh_cookie(response)
    return ApiResponse(success=True, message="Logged out successfully", data=None)


@router.post(
    "/forgot-password",
    response_model=ApiResponse[None],
    dependencies=[Depends(_password_reset_rate_limit)],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    """Initiate a single-use password reset without leaking whether the email exists."""
    AuthService(db).initiate_password_reset(payload.email, ip_address=_client_ip(request))
    return ApiResponse(
        success=True,
        message="If an account with that email exists, password reset instructions have been sent",
        data=None,
    )


@router.post(
    "/reset-password",
    response_model=ApiResponse[None],
    dependencies=[Depends(_password_reset_rate_limit)],
)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    """Complete a password reset using a single-use reset token."""
    AuthService(db).reset_password(payload, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Password has been reset", data=None)


@router.post("/tenant/activate", response_model=ApiResponse[TokenPairOut])
def activate_tenant(
    payload: TenantActivateRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> ApiResponse[TokenPairOut]:
    """Activate an owner-registered tenant profile and issue initial tokens."""
    pair = AuthService(db).activate_tenant(
        payload,
        ip_address=_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    _set_refresh_cookie(response, pair.refresh_token)
    return ApiResponse(success=True, message="Tenant account activated", data=pair)


@router.post("/verify-email", response_model=ApiResponse[UserOut])
def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ApiResponse[UserOut]:
    """Verify a user's email address with a single-use verification token."""
    user = AuthService(db).verify_email(payload.token, ip_address=_client_ip(request))
    return ApiResponse(success=True, message="Email address verified", data=user)


@router.post(
    "/resend-verification",
    response_model=ApiResponse[None],
    dependencies=[Depends(_email_rate_limit)],
)
def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ApiResponse[None]:
    """Resend email verification instructions without leaking whether an email is registered."""
    AuthService(db).resend_verification(payload.email, ip_address=_client_ip(request))
    return ApiResponse(
        success=True,
        message="If an unverified account matches that email, a verification link has been sent",
        data=None,
    )


@router.get("/me", response_model=ApiResponse[UserOut])
def get_me(
    identity: AuthenticatedIdentity = Depends(get_current_user),
) -> ApiResponse[UserOut]:
    """Return the authenticated user's identity and role context."""
    user = identity.user
    return ApiResponse(
        success=True,
        message="Authenticated user",
        data=UserOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            role=user.role,
            status=user.status,
            is_verified=user.is_verified,
            owner_id=identity.owner_id,
            tenant_id=identity.tenant_id,
        ),
    )
