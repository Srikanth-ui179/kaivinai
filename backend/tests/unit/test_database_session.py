"""Unit tests for asynchronous database session layer.

Validates engine creation, session factory configuration, URL sanitization,
and session lifecycle in isolation from live database infrastructure.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.db.session import (
    DatabaseConnectionError,
    check_database_health,
    create_database_engine,
    dispose_engine,
    get_async_session,
    get_engine,
    get_session_factory,
    sanitize_database_url,
    verify_pgvector_operation,
)


def test_sanitize_database_url_masks_password() -> None:
    """Verify passwords in connection strings are masked."""
    url = "postgresql+asyncpg://myuser:supersecretpassword@localhost:5432/mydb"
    sanitized = sanitize_database_url(url)
    assert "supersecretpassword" not in sanitized
    assert "***" in sanitized
    assert "myuser" in sanitized
    assert "localhost:5432/mydb" in sanitized


def test_sanitize_database_url_handles_malformed_url() -> None:
    """Verify malformed URLs do not crash the sanitizer."""
    assert sanitize_database_url("not-a-valid-url") == "***"


def test_create_database_engine_applies_settings() -> None:
    """Verify engine configuration reflects typed Settings parameters."""
    custom_settings = Settings(
        DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/kaivinai_dev",
        DB_POOL_SIZE=5,
        DB_MAX_OVERFLOW=10,
        DB_POOL_TIMEOUT=15.0,
        DB_POOL_RECYCLE=900,
        DB_POOL_PRE_PING=True,
        DB_ECHO=False,
    )
    engine = create_database_engine(custom_settings)
    assert engine.url.render_as_string(hide_password=True).endswith("/kaivinai_dev")
    from sqlalchemy.pool.impl import AsyncAdaptedQueuePool

    assert isinstance(engine.pool, AsyncAdaptedQueuePool)
    assert engine.pool.size() == 5


@pytest.mark.asyncio
async def test_engine_singleton_and_dispose_lifecycle() -> None:
    """Verify get_engine lazy initialization and dispose_engine resets state."""
    await dispose_engine()
    engine1 = get_engine()
    engine2 = get_engine()
    assert engine1 is engine2

    await dispose_engine()
    # After disposal, next get_engine should create a new engine
    engine3 = get_engine()
    assert engine3 is not engine1
    await dispose_engine()


def test_session_factory_properties() -> None:
    """Verify sessionmaker is configured with AsyncSession, autoflush=False, and expire_on_commit=False."""
    factory = get_session_factory()
    assert isinstance(factory, async_sessionmaker)
    assert factory.class_ is AsyncSession
    assert factory.kw.get("expire_on_commit") is False
    assert factory.kw.get("autoflush") is False


@pytest.mark.asyncio
async def test_get_async_session_lifecycle() -> None:
    """Verify session generator yields session and closes on exit."""
    mock_session = AsyncMock(spec=AsyncSession)
    mock_factory = MagicMock()
    mock_factory.return_value.__aenter__.return_value = mock_session
    mock_factory.return_value.__aexit__.return_value = None

    with patch("app.db.session.get_session_factory", return_value=mock_factory):
        session_gen = get_async_session()
        yielded = await anext(session_gen)
        assert yielded is mock_session
        mock_session.rollback.assert_not_called()

        with pytest.raises(StopAsyncIteration):
            await anext(session_gen)


@pytest.mark.asyncio
async def test_get_async_session_rolls_back_on_exception() -> None:
    """Verify session rolls back if an unhandled exception occurs."""
    mock_session = AsyncMock(spec=AsyncSession)
    mock_factory = MagicMock()
    mock_factory.return_value.__aenter__.return_value = mock_session
    mock_factory.return_value.__aexit__.return_value = None

    with patch("app.db.session.get_session_factory", return_value=mock_factory):
        session_gen = get_async_session()
        yielded = await anext(session_gen)
        assert yielded is mock_session

        with pytest.raises(RuntimeError, match="Test error inside session block"):
            try:
                raise RuntimeError("Test error inside session block")
            except Exception as err:
                await session_gen.athrow(err)

        mock_session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_check_database_health_failure_returns_false() -> None:
    """Verify health check returns False when database connection raises exception."""
    mock_engine = MagicMock()
    mock_engine.url = "postgresql+asyncpg://postgres:secret@127.0.0.1:9999/kaivinai_dev"
    mock_engine.connect.side_effect = ConnectionRefusedError("Connection refused")

    is_healthy = await check_database_health(mock_engine)
    assert is_healthy is False


@pytest.mark.asyncio
async def test_verify_pgvector_operation_failure_raises_sanitized_error() -> None:
    """Verify pgvector verification raises DatabaseConnectionError on failure."""
    mock_engine = MagicMock()
    mock_engine.url = "postgresql+asyncpg://postgres:secret@127.0.0.1:9999/kaivinai_dev"
    mock_engine.connect.side_effect = ConnectionRefusedError("Database offline")

    with pytest.raises(DatabaseConnectionError, match="Failed to execute pgvector operation"):
        await verify_pgvector_operation(mock_engine)
