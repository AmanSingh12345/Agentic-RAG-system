import json
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import StreamingResponse

from app.agent.graph import get_graph, initial_state
from app.api.v1.deps import get_current_user
from app.db.models import Source, SourceStatus, User
from app.db.session import get_db
from app.schemas.chat import ChatDecisionRequest, ChatRequest, ChatResponse, EvidenceItem
from app.token_usage.budgets import BudgetExceededError
from app.token_usage.reports import usage_for_trace_sync

router = APIRouter(prefix="/chat", tags=["chat"])


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _evidence_items(agent_result: dict) -> list[EvidenceItem]:
    return [
        EvidenceItem(
            id=e["id"],
            type=e["type"],
            title=e["path"] if e["type"] == "KB" else e["url"],
            url=e.get("url"),
            snippet=e["text"][:280],
            score=e["score"],
        )
        for e in agent_result["evidence"]
    ]


_STEP_MESSAGES = {
    "retrieve": "Searching your sources...",
    "grade": "Checking the evidence...",
    "web_search": "Checking websites...",
    "rewrite": "Rephrasing the search...",
    "generate": "Writing the answer...",
    "score": "Verifying the answer against the evidence...",
}


def _run_and_stream(initial_state_or_command, thread_id: str):
    """Shared by POST /chat and POST /chat/{run_id}/decision: invokes the
    graph, and depending on how it stops, yields either an
    "approval_required" event (web_search_gate fired - the *asking user*
    resumes via the decision endpoint), a "pending_review" event
    (review_gate fired - a *reviewer* resumes later via /api/v1/reviews;
    this request's SSE stream ends here and cannot be pushed the eventual
    outcome - see agent/nodes/review_gate.py's docstring), or "done" with
    the full §8.4 response, including real token usage (§10) for this
    trace_id. This is a plain (non-async) generator so Starlette runs it in
    a worker thread (StreamingResponse's default for sync iterables) rather
    than blocking the main event loop on the graph's LLM/web-search calls."""
    config = {"configurable": {"thread_id": thread_id}}

    result: dict = {}
    interrupts = None
    try:
        for mode, chunk in get_graph().stream(
            initial_state_or_command, config=config, stream_mode=["debug", "updates", "values"]
        ):
            if mode == "debug" and chunk.get("type") == "task":
                message = _STEP_MESSAGES.get(chunk["payload"]["name"])
                if message:
                    yield _sse_event("status", {"message": message})
            elif mode == "updates" and "__interrupt__" in chunk:
                interrupts = chunk["__interrupt__"]
            elif mode == "values":
                result = chunk
    except BudgetExceededError as exc:
        yield _sse_event("error", {"detail": str(exc)})
        return
    except Exception as exc:
        yield _sse_event("error", {"detail": f"could not run/resume {thread_id}: {exc}"})
        return

    if interrupts:
        payload = interrupts[0].value
        if payload["kind"] == "web_search":
            yield _sse_event(
                "approval_required",
                {"run_id": thread_id, "proposed_query": payload["query"]},
            )
            return
        if payload["kind"] == "review":
            yield _sse_event(
                "pending_review",
                {"run_id": thread_id, "review_item_id": payload["review_item_id"]},
            )
            return

    evidence = _evidence_items(result)
    yield _sse_event("evidence", {"evidence": [e.model_dump() for e in evidence]})

    response = ChatResponse(
        answer=result["answer"],
        source_used=result["source_used"],
        confidence=result["confidence"],
        groundedness=result["groundedness"],
        band=result["band"],
        evidence=evidence,
        claims=[dict(c) for c in result["claims"]],
        review_status=result["review_status"],
        usage=usage_for_trace_sync(thread_id),
        trace_id=thread_id,
    )
    yield _sse_event("done", response.model_dump())


@router.post("")
async def chat(
    body: ChatRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """§12.2: POST /api/v1/chat (SSE)."""
    result = await db.scalars(
        select(Source).where(Source.id.in_(body.source_ids), Source.status == SourceStatus.READY)
    )
    readable_sources = [s for s in result.all() if user.role.value in s.allowed_roles]
    source_ids = [str(s.id) for s in readable_sources]

    thread_id = str(uuid.uuid4())
    state = initial_state(
        question=body.question,
        source_ids=source_ids,
        allowed_roles=[user.role.value],
        user_id=str(user.id),
        session_id=thread_id,  # no multi-turn conversation concept yet - one chat call, one session
        trace_id=thread_id,
    )

    return StreamingResponse(_run_and_stream(state, thread_id), media_type="text/event-stream")


@router.post("/{run_id}/decision")
async def submit_decision(
    run_id: str,
    body: ChatDecisionRequest,
    user: User = Depends(get_current_user),
) -> StreamingResponse:
    """§12.2: POST /api/v1/chat/{run_id}/decision (asking user). Resumes a
    run paused at web_search_gate - §11: "Shows the exact query first.\""""
    from langgraph.types import Command

    return StreamingResponse(
        _run_and_stream(Command(resume=body.approved), run_id), media_type="text/event-stream"
    )
