"""Small Redis cache. Fails open: if Redis is unreachable, callers just do the work."""
import hashlib
import json
import logging
from functools import lru_cache

import redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache
def _client() -> redis.Redis:
    settings = get_settings()
    return redis.Redis(
        host=settings.redis_host, port=settings.redis_port,
        decode_responses=True, socket_timeout=1, socket_connect_timeout=1,
    )


def make_key(namespace: str, *parts: str) -> str:
    digest = hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()
    return f"rag:{namespace}:{digest}"


def cache_get(key: str) -> str | None:
    try:
        return _client().get(key)
    except redis.RedisError as exc:
        logger.warning("cache read failed: %s", exc)
        return None


def cache_put(key: str, value: str, ttl_seconds: int) -> None:
    try:
        _client().setex(key, ttl_seconds, value)
    except redis.RedisError as exc:
        logger.warning("cache write failed: %s", exc)
