import uuid
from dataclasses import dataclass

from app.db.pool import get_pool


@dataclass
class UsageRecord:
    user_id: uuid.UUID
    session_id: str
    trace_id: str
    node: str
    provider: str
    model: str
    tier: str
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    latency_ms: float
    estimated_cost: float
    status: str


def record_usage(usage: UsageRecord) -> None:
    """Plain sync psycopg, same reasoning as review_gate.py: this gets
    called from model_router/gateway.py, which runs inside LangGraph nodes -
    code that may execute on a worker thread or directly on the main event
    loop depending on the call path, and mixing asyncpg connections across
    those corrupts their state (see AGENTIC_RAG_DESIGN.md Phase 4 notes in
    the README). One insert per call is cheap enough that a short-lived
    connection per call is fine - no pooling needed here."""
    with get_pool().connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO token_usage
                    (id, timestamp, user_id, session_id, trace_id, node, provider, model, tier,
                     input_tokens, output_tokens, cached_tokens, latency_ms, estimated_cost, status)
                VALUES (%s, now(), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    uuid.uuid4(),
                    usage.user_id,
                    usage.session_id,
                    usage.trace_id,
                    usage.node,
                    usage.provider,
                    usage.model,
                    usage.tier,
                    usage.input_tokens,
                    usage.output_tokens,
                    usage.cached_tokens,
                    usage.latency_ms,
                    usage.estimated_cost,
                    usage.status,
                ),
            )
