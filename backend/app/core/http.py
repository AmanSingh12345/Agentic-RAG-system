"""Shared keep-alive HTTP client for this system's own services (Ollama,
SearXNG), so each call reuses a connection instead of opening a new one."""
from functools import lru_cache

import httpx


@lru_cache
def get_http() -> httpx.Client:
    return httpx.Client(limits=httpx.Limits(max_connections=20, max_keepalive_connections=10), timeout=15)
