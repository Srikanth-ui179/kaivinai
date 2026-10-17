"""Authoritative asynchronous PostgreSQL connection layer and session management.

Phase 13 Infrastructure Architecture & Phase 14 Stage 05 Specification:
- AsyncEngine powered by asyncpg driver.
- Configurable connection pool lifecycle with pre-ping validation.
- async_sessionmaker factory with explicit transaction and error handling.
- Sanitized diagnostic logging protecting credentials.
- Lightweight connectivity health check (SELECT 1).
- Runtime verification of pgvector vector cosine distance operations.
- STRICT INVARIANT: Zero table creations, zero ORM domain models, zero Alembic migrations.
"""

import logging
from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class DatabaseConnectionError(RuntimeError):
    """Raised when database connectivity or pgvector operations fail."""


def sanitize_database_url(url: str) -> str:
    """Render a database URL with sensitive credentials masked."""
    try:
        return make_url(url).render_as_string(hide_password=True)
    except Exception:
        return "***"


# Module-level singleton engine and session factory references
_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def create_database_engine(
    settings: Settings | None = None,
    **kwargs: Any,
) -> AsyncEngine:
    """Create a new SQLAlchemy AsyncEngine instance configured from typed Settings."""
    cfg = settings or get_settings()
    engine_kwargs: dict[str, Any] = {
        "echo": cfg.DB_ECHO,
        "pool_size": cfg.DB_POOL_SIZE,
        "max_overflow": cfg.DB_MAX_OVERFLOW,
        "pool_timeout": cfg.DB_POOL_TIMEOUT,
        "pool_recycle": cfg.DB_POOL_RECYCLE,
        "pool_pre_ping": cfg.DB_POOL_PRE_PING,
    }
    engine_kwargs.update(kwargs)
    return create_async_engine(cfg.DATABASE_URL, **engine_kwargs)


def get_engine(settings: Settings | None = None) -> AsyncEngine:
    """Return the lazily-initialized singleton AsyncEngine instance."""
    global _engine
    if _engine is None:
        _engine = create_database_engine(settings=settings)
    return _engine


def get_session_factory(
    engine: AsyncEngine | None = None,
) -> async_sessionmaker[AsyncSession]:
    """Return a configured async_sessionmaker factory."""
    global _session_factory
    if engine is not None:
        return async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


async def dispose_engine() -> None:
    """Dispose of the cached AsyncEngine connection pool and reset factory."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
    _session_factory = None


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an asynchronous database session with clean error and rollback handling."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def check_database_health(engine: AsyncEngine | None = None) -> bool:
    """Execute a lightweight connectivity health check against PostgreSQL.

    Returns True if database is reachable and responds to 'SELECT 1'.
    Returns False on connection failure without exposing credentials.
    """
    target_engine = engine or get_engine()
    try:
        async with target_engine.connect() as conn:
            result = await conn.execute(text("SELECT 1;"))
            return result.scalar() == 1
    except Exception as err:
        orig = getattr(err, "orig", None)
        orig_err = orig if orig is not None else err
        err_type = type(orig_err).__name__
        err_msg = str(orig_err)[:500]
        logger.warning(
            "Database health probe failed for %s: %s: %s",
            sanitize_database_url(str(target_engine.url)),
            err_type,
            err_msg,
        )
        return False


async def verify_pgvector_operation(engine: AsyncEngine | None = None) -> float:
    """Execute a real vector cosine distance computation via the pgvector extension.

    Proves that the application async connection layer can execute vector
    operations against PostgreSQL 16 + pgvector.

    Zero tables, zero ORM models, zero permanent schema changes.
    """
    target_engine = engine or get_engine()
    try:
        async with target_engine.connect() as conn:
            query = text(
                "SELECT '[1.0, 2.0, 3.0]'::vector <=> '[1.0, 2.0, 4.0]'::vector AS cosine_dist;"
            )
            result = await conn.execute(query)
            dist = result.scalar()
            if dist is None or not isinstance(dist, (int, float)):
                raise DatabaseConnectionError(
                    f"Unexpected scalar result from pgvector calculation: {dist!r}"
                )
            return float(dist)
    except Exception as err:
        if isinstance(err, DatabaseConnectionError):
            raise
        logger.error(
            "pgvector operation failed for %s: %s",
            sanitize_database_url(str(target_engine.url)),
            type(err).__name__,
        )
        raise DatabaseConnectionError(
            f"Failed to execute pgvector operation: {type(err).__name__}"
        ) from err
