import json
import uuid

from langchain_core.runnables import RunnableConfig

from app.agent.state import AgentState
from app.db.pool import get_pool
from app.hitl.gates import request_approval


def _reason_for(state: AgentState) -> str:
    if any(c["verdict"] == "contradicted" for c in state["claims"]):
        return "contradicted"
    return "low_band"


def _get_or_create_review_item(state: AgentState, thread_id: str) -> str:
    """Plain sync psycopg, not the async SQLAlchemy stack: LangGraph's
    interrupt() re-runs this whole node function from the top on every
    resume (see review_gate() below), and this write needs to happen
    regardless of which thread/event-loop the node happens to execute on -
    mixing asyncpg connections across event loops/threads corrupts their
    internal state (observed directly: an AttributeError deep in asyncpg's
    proactor handling), whereas sync psycopg has no such binding. Idempotent
    on thread_id for the same reason create_review_item used to need to be."""
    with get_pool().connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM review_items WHERE thread_id = %s", (thread_id,))
            existing = cur.fetchone()
            if existing:
                return str(existing["id"])

            item_id = uuid.uuid4()
            cur.execute(
                """
                INSERT INTO review_items
                    (id, thread_id, question, draft_answer, evidence, confidence,
                     groundedness, reason, status, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'pending', now(), now())
                """,
                (
                    item_id,
                    thread_id,
                    state["question"],
                    state["answer"],
                    json.dumps(state["evidence"]),
                    state["confidence"],
                    state["groundedness"],
                    _reason_for(state),
                ),
            )
            return str(item_id)


def review_gate(state: AgentState, config: RunnableConfig) -> AgentState:
    """§11: "Low-band or contradicted answer | Reviewer | Stops unsupported
    answers." Unlike the web-search gate, this is resumed by a *different*
    person (a reviewer) at a later time via GET/POST /api/v1/reviews, so the
    pending run is written to a queryable table first (hitl/review_queue.py
    exposes this same table for async FastAPI endpoints) - the reviewer has
    no other way to discover this paused thread_id.

    Known gap: because the reviewer resumes this from a separate HTTP
    request, the asking user's original chat call cannot be streamed the
    eventual outcome - see api/v1/chat.py's docstring on the "pending_review"
    event for the honest limit of this simplification."""
    thread_id = config["configurable"]["thread_id"]
    review_item_id = _get_or_create_review_item(state, thread_id)

    decision = request_approval(
        "review",
        {
            "review_item_id": review_item_id,
            "question": state["question"],
            "draft_answer": state["answer"],
            "band": state["band"],
        },
    )

    status = decision.get("status")
    if status == "approved":
        return {**state, "review_status": "approved"}
    if status == "edited":
        return {**state, "answer": decision["final_answer"], "review_status": "edited"}
    # rejected
    return {
        **state,
        "answer": "This answer did not pass review and has been withheld.",
        "source_used": "NONE",
        "review_status": "rejected",
    }
