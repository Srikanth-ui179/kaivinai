"""Authoritative FastAPI backend monolith application shell.

Phase 13 Section 6 & Phase 14 Stage 08 Specification:
- ASGI application initialization and lifespan management.
- CORS middleware configured from strongly-typed Settings.
- Correlation ID propagation via X-Correlation-ID headers.
- Standardized, non-leaking exception handling.
- Health probes mounted under /health (GET /health/live and GET /health/ready).
- STRICT INVARIANT: Zero premature business domain routes (/v1/auth, /v1/claims, etc. reserved for Stage 09+).
"""

import logging
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import (
    reset_correlation_id,
    set_correlation_id,
    setup_logging,
    validate_and_sanitize_correlation_id,
)
from app.db.session import dispose_engine

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application startup and graceful shutdown."""
    cfg = getattr(app.state, "settings", get_settings())
    setup_logging(
        service_name=cfg.PROJECT_NAME.lower(),
        log_level="DEBUG" if cfg.DEBUG else "INFO",
    )
    logger.info(
        "Starting %s (%s) in '%s' environment",
        cfg.PROJECT_NAME,
        cfg.VERSION,
        cfg.ENVIRONMENT,
    )
    yield
    logger.info("Initiating graceful shutdown for %s", cfg.PROJECT_NAME)
    await dispose_engine()
    logger.info("Shutdown complete.")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct and configure the authoritative FastAPI application shell."""
    cfg = settings or get_settings()

    application = FastAPI(
        title=cfg.PROJECT_NAME,
        version=cfg.VERSION,
        description="Authoritative FastAPI backend monolith for Kaivinai craft preservation platform",
        docs_url="/docs" if cfg.DEBUG or cfg.ENVIRONMENT != "production" else None,
        redoc_url="/redoc" if cfg.DEBUG or cfg.ENVIRONMENT != "production" else None,
        lifespan=lifespan,
    )

    # Store settings in application state
    application.state.settings = cfg

    # 1. CORS Middleware
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 2. Correlation ID & Operational Request Logging Middleware
    @application.middleware("http")
    async def correlation_id_middleware(request: Request, call_next: Any) -> Response:
        raw_corr_id = request.headers.get("X-Correlation-ID") or request.headers.get("X-Request-ID")
        correlation_id = validate_and_sanitize_correlation_id(raw_corr_id)

        token = set_correlation_id(correlation_id)
        request.state.correlation_id = correlation_id
        start_time = time.perf_counter()

        try:
            response: Response = await call_next(request)
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            response.headers["X-Correlation-ID"] = correlation_id

            # Emit structured operational telemetry
            logger.info(
                "HTTP request completed",
                extra={
                    "event": "http_request",
                    "endpoint": request.url.path,
                    "method": request.method,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                    "correlation_id": correlation_id,
                },
            )
            return response
        finally:
            reset_correlation_id(token)

    # 3. Standardized Exception Handlers
    register_exception_handlers(application)

    # 4. Health Probes
    application.include_router(health_router, prefix="/health", tags=["health"])

    # 5. Versioned Incremental API (Stage 09: /v1/auth/*)
    application.include_router(api_v1_router, prefix=cfg.API_V1_STR)

    return application


# Global ASGI application instance
app = create_app()
