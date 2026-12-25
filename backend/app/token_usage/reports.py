import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import TokenUsage


async def usage_for_user(db: AsyncSession, user_id: uuid.UUID, days: int = 30) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    result = await db.execute(
        select(
            func.count(TokenUsage.id),
            func.coalesce(func.sum(TokenUsage.input_tokens), 0),
            func.coalesce(func.sum(TokenUsage.output_tokens), 0),
            func.coalesce(func.sum(TokenUsage.cached_tokens), 0),
            func.coalesce(func.sum(TokenUsage.estimated_cost), 0.0),
        ).where(TokenUsage.user_id == user_id, TokenUsage.timestamp >= since)
    )
    calls, input_tokens, output_tokens, cached_tokens, cost = result.one()
    return {
        "calls": calls,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cached_tokens": cached_tokens,
        "estimated_cost": cost,
        "period_days": days,
    }


def usage_for_trace_sync(trace_id: str) -> dict:
    """Populates ChatResponse.usage (§8.4) for a single chat request - every
    node's LLM call shares the same trace_id (= the chat run_id).

    Plain sync psycopg, not the async SQLAlchemy session used below: this is
    called from api/v1/chat.py's SSE generator, which Starlette runs via a
    worker thread (see that module's docstring) alongside the LangGraph
    invoke() call - same cross-event-loop reasoning as ledger.py/budgets.py."""
    import psycopg

    from app.core.config import get_settings

    settings = get_settings()
    with psycopg.connect(settings.psycopg_database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COALESCE(SUM(input_tokens), 0), COALESCE(SUM(output_tokens), 0),
                       ARRAY_AGG(DISTINCT model)
                FROM token_usage WHERE trace_id = %s
                """,
                (trace_id,),
            )
            input_tokens, output_tokens, models = cur.fetchone()
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "models": models or [],
    }


async def usage_summary(db: AsyncSession, days: int = 30) -> dict:
    """§10's usage page: "tokens by user, model and node; cache hit rate;
    p50 and p95 latency." """
    since = datetime.now(timezone.utc) - timedelta(days=days)

    by_model = await db.execute(
        select(
            TokenUsage.model,
            func.count(TokenUsage.id),
            func.coalesce(func.sum(TokenUsage.input_tokens + TokenUsage.output_tokens), 0),
        )
        .where(TokenUsage.timestamp >= since)
        .group_by(TokenUsage.model)
    )
    by_node = await db.execute(
        select(
            TokenUsage.node,
            func.count(TokenUsage.id),
            func.coalesce(func.sum(TokenUsage.input_tokens + TokenUsage.output_tokens), 0),
        )
        .where(TokenUsage.timestamp >= since)
        .group_by(TokenUsage.node)
    )
    by_user = await db.execute(
        select(
            TokenUsage.user_id,
            func.count(TokenUsage.id),
            func.coalesce(func.sum(TokenUsage.input_tokens + TokenUsage.output_tokens), 0),
        )
        .where(TokenUsage.timestamp >= since)
        .group_by(TokenUsage.user_id)
    )

    totals = await db.execute(
        select(
            func.count(TokenUsage.id),
            func.coalesce(func.sum(TokenUsage.cached_tokens), 0),
            func.coalesce(func.sum(TokenUsage.input_tokens), 0),
            func.percentile_cont(0.5).within_group(TokenUsage.latency_ms),
            func.percentile_cont(0.95).within_group(TokenUsage.latency_ms),
        ).where(TokenUsage.timestamp >= since)
    )
    total_calls, cached_tokens, input_tokens, p50, p95 = totals.one()
    cache_hit_rate = (cached_tokens / input_tokens) if input_tokens else 0.0

    return {
        "period_days": days,
        "total_calls": total_calls,
        "cache_hit_rate": cache_hit_rate,
        "latency_p50_ms": p50,
        "latency_p95_ms": p95,
        "by_model": [{"model": m, "calls": c, "tokens": t} for m, c, t in by_model],
        "by_node": [{"node": n, "calls": c, "tokens": t} for n, c, t in by_node],
        "by_user": [{"user_id": str(u), "calls": c, "tokens": t} for u, c, t in by_user],
    }
