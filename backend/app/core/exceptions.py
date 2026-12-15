import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_request_id

logger = logging.getLogger("pg_connect.exceptions")


class AppError(Exception):
    """Base application error rendered via the standard error envelope."""

    def __init__(
        self,
        *,
        status_code: int,
        error_code: str,
        message: str,
    ) -> None:
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        super().__init__(message)


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Authentication required", error_code: str = "UNAUTHORIZED") -> None:
        super().__init__(status_code=status.HTTP_401_UNAUTHORIZED, error_code=error_code, message=message)


class ForbiddenError(AppError):
    def __init__(self, message: str = "You do not have permission to perform this action", error_code: str = "FORBIDDEN") -> None:
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, error_code=error_code, message=message)


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found", error_code: str = "NOT_FOUND") -> None:
        super().__init__(status_code=status.HTTP_404_NOT_FOUND, error_code=error_code, message=message)


class ConflictError(AppError):
    def __init__(self, message: str = "Resource conflict", error_code: str = "CONFLICT") -> None:
        super().__init__(status_code=status.HTTP_409_CONFLICT, error_code=error_code, message=message)


class ValidationAppError(AppError):
    def __init__(self, message: str = "Invalid request data", error_code: str = "VALIDATION_ERROR") -> None:
        super().__init__(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, error_code=error_code, message=message)


class RateLimitError(AppError):
    def __init__(self, message: str = "Too many requests; please try again later", error_code: str = "RATE_LIMIT_EXCEEDED") -> None:
        super().__init__(status_code=status.HTTP_429_TOO_MANY_REQUESTS, error_code=error_code, message=message)


class EmailDeliveryError(AppError):
    def __init__(
        self,
        message: str = "Unable to deliver email right now; please try again shortly",
        error_code: str = "EMAIL_DELIVERY_FAILED",
    ) -> None:
        super().__init__(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, error_code=error_code, message=message)


def _error_payload(*, message: str, error_code: str) -> dict[str, object]:
    return {
        "success": False,
        "message": message,
        "error_code": error_code,
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global exception handlers returning the standard error envelope."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(message=exc.message, error_code=exc.error_code),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        first_err = exc.errors()[0] if exc.errors() else None
        if first_err:
            loc = ".".join(str(part) for part in first_err.get("loc", []) if part != "body")
            msg = f"{loc}: {first_err.get('msg', 'Invalid value')}" if loc else first_err.get("msg", "Validation error")
        else:
            msg = "Request validation failed"
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_error_payload(message=msg, error_code="VALIDATION_ERROR"),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code_map = {
            400: "BAD_REQUEST",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            409: "CONFLICT",
            429: "RATE_LIMIT_EXCEEDED",
        }
        error_code = code_map.get(exc.status_code, f"HTTP_{exc.status_code}")
        message = str(exc.detail) if exc.detail else "Request failed"
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(message=message, error_code=error_code),
        )

    @app.exception_handler(Exception)
    async def handle_unhandled_exception(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error (request_id=%s): %s", get_request_id(), type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(
                message="An internal server error occurred",
                error_code="INTERNAL_SERVER_ERROR",
            ),
        )
