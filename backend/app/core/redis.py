"""Authoritative Redis connection and health verification primitives.

Provides non-blocking health check verification for the FastAPI readiness probe.
"""

import logging
from typing import Any

import redis.asyncio as aioredis

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def get_redis_client(redis_url: str | None = None) -> aioredis.Redis:
    """Return an asynchronous Redis client instance."""
    target_url = redis_url or get_settings().REDIS_URL
    return aioredis.from_url(
        target_url,
        decode_responses=True,
        socket_connect_timeout=2.0,
        socket_timeout=2.0,
    )


async def check_redis_health(
    redis_url: str | None = None,
    timeout_seconds: float = 2.0,
    **kwargs: Any,
) -> bool:
    """Execute a lightweight PING check against Redis.

    Returns True if Redis is reachable and responds with PONG.
    Returns False on connection failure or timeout without leaking credentials.
    """
    target_url = redis_url or get_settings().REDIS_URL
    client: aioredis.Redis | None = None
    try:
        client = aioredis.from_url(
            target_url,
            socket_connect_timeout=timeout_seconds,
            socket_timeout=timeout_seconds,
            **kwargs,
        )
        pong = await client.ping()
        return bool(pong)
    except Exception as err:
        logger.warning(
            "Redis health probe failed: %s (%s)",
            type(err).__name__,
            str(err)[:100],
        )
        return False
    finally:
        if client is not None:
            try:
                await client.aclose()
            except Exception:
                pass
