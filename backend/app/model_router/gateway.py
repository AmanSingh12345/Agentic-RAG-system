import time
import uuid
from functools import lru_cache
from pathlib import Path

import httpx
import yaml

from app.core.cache import cache_get, cache_put, make_key
from app.core.config import get_settings
from app.core.http import get_http
from app.model_router.scorer import TaskSignals, tier_for
from app.token_usage.budgets import enforce_budget
from app.token_usage.ledger import UsageRecord, record_usage

_TIERS_PATH = Path(__file__).parent / "tiers.yaml"


@lru_cache
def _load_tiers() -> dict:
    return yaml.safe_load(_TIERS_PATH.read_text())


def _call_ollama(model: str, system: str, user: str, temperature: float) -> dict:
    settings = get_settings()
    resp = get_http().post(
        f"{settings.ollama_base_url}/api/chat",
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {"temperature": temperature, "num_ctx": 4096},
            "keep_alive": "10m",
        },
        timeout=240,  # CPU inference under load (several models loaded in one process) can be slow
    )
    resp.raise_for_status()
    return resp.json()


def call_llm(
    system: str,
    user: str,
    *,
    user_id: str,
    session_id: str,
    trace_id: str,
    node: str,
    signals: TaskSignals | None = None,
    temperature: float = 0,
) -> str:
    """The single place every LLM call goes through (§9's model_router).
    Enforces the token budget (§10) before calling, scores task complexity
    into a tier (§9) to pick a model from tiers.yaml, and writes one ledger
    row per call regardless of outcome.

    Known simplification: tier escalation on a Low-band score
    (model_router/scorer.py's escalate()) isn't wired into a retry loop here
    - with only one local model configured, every tier currently resolves
    to the same model, so escalating would change nothing observable yet.
    Revisit once a second, larger-tier model/provider is actually added."""
    enforce_budget(uuid.UUID(user_id))

    tiers = _load_tiers()
    signals = signals or TaskSignals()
    tier = tier_for(signals)
    if signals.is_generation:  # answers need more than the smallest model
        tier = "large" if signals.is_multi_step else "medium"
    tier_config = tiers["tiers"][tier]
    provider = tier_config["provider"]
    model = tier_config["model"]

    start = time.perf_counter()
    status = "ok"
    input_tokens = output_tokens = cached_tokens = 0
    content = ""

    cache_key = make_key("llm", model, system, user)
    try:
        cached = cache_get(cache_key) if temperature == 0 else None
        if cached is not None:
            data = {"message": {"content": cached}}
        elif provider == "ollama":
            try:
                data = _call_ollama(model, system, user, temperature)
            except httpx.HTTPStatusError as exc:
                fallback = tiers["tiers"]["small"]["model"]
                if exc.response.status_code != 404 or model == fallback:
                    raise
                model = fallback  # larger model not downloaded yet
                data = _call_ollama(model, system, user, temperature)
        else:
            raise ValueError(f"unknown provider {provider!r} in tiers.yaml")
        if cached is None and temperature == 0:
            cache_put(cache_key, data["message"]["content"], 3600)

        content = data["message"]["content"]
        input_tokens = data.get("prompt_eval_count", 0)
        output_tokens = data.get("eval_count", 0)
        cached_tokens = data.get("prompt_eval_cached_count", 0)
    except Exception:
        status = "error"
        raise
    finally:
        latency_ms = (time.perf_counter() - start) * 1000
        record_usage(
            UsageRecord(
                user_id=uuid.UUID(user_id),
                session_id=session_id,
                trace_id=trace_id,
                node=node,
                provider=provider,
                model=model,
                tier=tier,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cached_tokens=cached_tokens,
                latency_ms=latency_ms,
                estimated_cost=0.0,  # local model - no per-token cost to attribute
                status=status,
            )
        )

    return content
