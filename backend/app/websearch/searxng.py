import json

from app.core.cache import cache_get, cache_put, make_key
from app.core.config import get_settings
from app.core.http import get_http
from app.websearch.base import WebResult


def search(query: str, max_results: int = 5) -> list[WebResult]:
    settings = get_settings()
    key = make_key("search", query)
    cached = cache_get(key)
    if cached is not None:
        data = json.loads(cached)
    else:
        resp = get_http().get(f"{settings.searxng_base_url}/search", params={"q": query, "format": "json"})
        resp.raise_for_status()
        data = resp.json()
        if data.get("results"):
            cache_put(key, resp.text, 600)

    results = []
    for item in data.get("results", [])[:max_results]:
        results.append(
            WebResult(
                title=item.get("title", ""),
                url=item.get("url", ""),
                snippet=item.get("content", ""),
            )
        )
    return results
