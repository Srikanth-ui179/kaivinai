"""Authoritative unified API error models and exception handlers.

Fulfills Phase 10 API Contracts Section 17.1:
- Standardized error envelope (code, message, category, http_status, correlation_id, details).
- Safe exception handling ensuring internal traces, credentials, and connection strings
  are never leaked across client boundaries.
"""

from enum import StrEnum
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException


class ErrorCategory(StrEnum):
    """Classification taxonomy for API errors."""

    VALIDATION_ERROR = "VALIDATION_ERROR"
    AUTHENTICATION_ERROR = "AUTHENTICATION_ERROR"
    AUTHORIZATION_ERROR = "AUTHORIZATION_ERROR"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    RATE_LIMIT_ERROR = "RATE_LIMIT_ERROR"
    TECHNICAL_ERROR = "TECHNICAL_ERROR"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"


class ErrorDetail(BaseModel):
    """Inner payload of standardized APIError response."""

    code: str
    message: str
    category: str
    http_status: int
    correlation_id: str | None = None
    details: dict[str, Any] | None = None


class APIErrorResponse(BaseModel):
    """Standardized root error envelope matching Phase 10 Section 17.1."""

    error: ErrorDetail


class AppError(Exception):
    """Base exception for application-level domain and technical errors."""

    def __init__(
        self,
        message: str,
        code: str = "INTERNAL_ERROR",
        category: str = ErrorCategory.TECHNICAL_ERROR,
        http_status: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.category = category
        self.http_status = http_status
        self.details = details or {}


class NotFoundError(AppError):
    """Raised when a requested resource does not exist."""

    def __init__(
        self,
        message: str = "Resource not found",
        code: str = "RESOURCE_NOT_FOUND",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code=code,
            category=ErrorCategory.NOT_FOUND,
            http_status=status.HTTP_404_NOT_FOUND,
            details=details,
        )


class ConflictError(AppError):
    """Raised when an operation conflicts with existing resource state."""

    def __init__(
        self,
        message: str = "Resource state conflict",
        code: str = "STATE_CONFLICT",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code=code,
            category=ErrorCategory.CONFLICT,
            http_status=status.HTTP_409_CONFLICT,
            details=details,
        )


class ValidationError(AppError):
    """Raised when request payload or data fails domain validation."""

    def __init__(
        self,
        message: str = "Invalid request payload or parameters",
        code: str = "VALIDATION_ERROR",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code=code,
            category=ErrorCategory.VALIDATION_ERROR,
            http_status=status.HTTP_400_BAD_REQUEST,
            details=details,
        )


class AuthenticationError(AppError):
    """Raised when authentication credentials are missing, invalid, or expired."""

    def __init__(
        self,
        message: str = "Authentication required or credentials invalid",
        code: str = "AUTHENTICATION_FAILED",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code=code,
            category=ErrorCategory.AUTHENTICATION_ERROR,
            http_status=status.HTTP_401_UNAUTHORIZED,
            details=details,
        )


class AuthorizationError(AppError):
    """Raised when an authenticated actor has insufficient permissions for an operation."""

    def __init__(
        self,
        message: str = "Operation not permitted under current security context",
        code: str = "INSUFFICIENT_PERMISSIONS",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code=code,
            category=ErrorCategory.AUTHORIZATION_ERROR,
            http_status=status.HTTP_403_FORBIDDEN,
            details=details,
        )


def _get_correlation_id(request: Request) -> str | None:
    """Extract correlation ID from request state or header."""
    corr_id: str | None = getattr(request.state, "correlation_id", None)
    if not corr_id:
        corr_id = request.headers.get("X-Correlation-ID") or request.headers.get("X-Request-ID")
    return corr_id


def create_error_response(
    code: str,
    message: str,
    category: str,
    http_status: int,
    correlation_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    """Construct a JSONResponse conforming to APIErrorResponse envelope."""
    payload = APIErrorResponse(
        error=ErrorDetail(
            code=code,
            message=message,
            category=category,
            http_status=http_status,
            correlation_id=correlation_id,
            details=details,
        )
    ).model_dump(exclude_none=True)

    headers = {}
    if correlation_id:
        headers["X-Correlation-ID"] = correlation_id

    return JSONResponse(status_code=http_status, content=payload, headers=headers)


def register_exception_handlers(app: FastAPI) -> None:
    """Register standardized exception handlers on the FastAPI application."""

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return create_error_response(
            code=exc.code,
            message=exc.message,
            category=exc.category,
            http_status=exc.http_status,
            correlation_id=_get_correlation_id(request),
            details=exc.details if exc.details else None,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code_map = {
            status.HTTP_404_NOT_FOUND: ("NOT_FOUND", ErrorCategory.NOT_FOUND),
            status.HTTP_401_UNAUTHORIZED: (
                "UNAUTHORIZED",
                ErrorCategory.AUTHENTICATION_ERROR,
            ),
            status.HTTP_403_FORBIDDEN: (
                "FORBIDDEN",
                ErrorCategory.AUTHORIZATION_ERROR,
            ),
            status.HTTP_405_METHOD_NOT_ALLOWED: (
                "METHOD_NOT_ALLOWED",
                ErrorCategory.TECHNICAL_ERROR,
            ),
            status.HTTP_503_SERVICE_UNAVAILABLE: (
                "SERVICE_UNAVAILABLE",
                ErrorCategory.SERVICE_UNAVAILABLE,
            ),
        }
        code, category = code_map.get(
            exc.status_code, ("HTTP_ERROR", ErrorCategory.TECHNICAL_ERROR)
        )
        return create_error_response(
            code=code,
            message=str(exc.detail) if exc.detail else "HTTP Error",
            category=category,
            http_status=exc.status_code,
            correlation_id=_get_correlation_id(request),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = [
            {
                "field": ".".join(str(loc) for loc in err["loc"]),
                "message": err["msg"],
                "type": err["type"],
            }
            for err in exc.errors()
        ]
        http_422 = getattr(
            status,
            "HTTP_422_UNPROCESSABLE_CONTENT",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
        return create_error_response(
            code="REQUEST_VALIDATION_FAILED",
            message="Request body or parameter validation failed",
            category=ErrorCategory.VALIDATION_ERROR,
            http_status=http_422,
            correlation_id=_get_correlation_id(request),
            details={"validation_errors": errors},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        # Non-leaking internal error: avoid exposing tracebacks, credentials, or SQL syntax
        return create_error_response(
            code="INTERNAL_SERVER_ERROR",
            message="An unexpected internal server error occurred",
            category=ErrorCategory.TECHNICAL_ERROR,
            http_status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            correlation_id=_get_correlation_id(request),
        )
