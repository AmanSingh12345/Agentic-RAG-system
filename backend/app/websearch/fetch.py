"""Read-only page reader for the web fallback (§20): plain GET requests, no
scripts run, nothing submitted. URLs come from search results or the user's
question, so private and internal addresses are refused on every redirect."""
import ipaddress
import logging
import socket
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from app.core.cache import cache_get, cache_put, make_key

logger = logging.getLogger(__name__)

MAX_BYTES = 1_000_000
MAX_REDIRECTS = 3
CACHE_TTL = 3600


def is_public_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            return False
        if parts.port not in (None, 80, 443):
            return False
        infos = socket.getaddrinfo(parts.hostname, None)
        return all(ipaddress.ip_address(i[4][0].split("%")[0]).is_global for i in infos)
    except (ValueError, OSError):
        return False


def _download(url: str) -> str:
    # A fresh client per page, so no cookies carry over between sites.
    with httpx.Client(timeout=8, follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            if not is_public_url(url):
                return ""
            with client.stream("GET", url, headers={"User-Agent": "agentic-rag-reader"}) as resp:
                if resp.is_redirect:
                    url = urljoin(url, resp.headers.get("location", ""))
                    continue
                kind = resp.headers.get("content-type", "")
                if resp.status_code != 200 or not kind.startswith(("text/html", "text/plain")):
                    return ""
                body = b""
                for block in resp.iter_bytes():
                    body += block
                    if len(body) >= MAX_BYTES:
                        break
                text = body[:MAX_BYTES].decode(resp.encoding or "utf-8", errors="replace")
                if kind.startswith("text/plain"):
                    return text
                soup = BeautifulSoup(text, "html.parser")
                for tag in soup(["script", "style", "noscript", "nav", "header", "footer", "aside", "form"]):
                    tag.decompose()
                return soup.get_text("\n", strip=True)
    return ""


def fetch_text(url: str) -> str:
    key = make_key("page", url)
    cached = cache_get(key)
    if cached is not None:
        return cached
    try:
        text = _download(url)
    except Exception as exc:  # noqa: BLE001 - one bad page must not fail the answer
        logger.warning("could not read %s: %s", url, exc)
        return ""
    if text:
        cache_put(key, text, CACHE_TTL)
    return text


def fetch_many(urls: list[str]) -> list[str]:
    """Reads pages in parallel, in the order given."""
    if not urls:
        return []
    with ThreadPoolExecutor(max_workers=5) as pool:
        return list(pool.map(fetch_text, urls))
