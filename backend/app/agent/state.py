from typing import Literal, TypedDict

from app.rag_pipeline.corrective.grader import Grade
from app.scoring.claims import Claim


class Evidence(TypedDict):
    id: str  # "E1", "E2", ... - stable within one answer, for citation refs
    type: Literal["KB", "WEB"]
    content_type: str  # "code" | "markdown" | "config" | "text" | "web"
    path: str
    repo: str | None
    commit_sha: str | None
    start_line: int | None
    end_line: int | None
    url: str | None
    text: str
    score: float


class AgentState(TypedDict):
    """Full state per AGENTIC_RAG_DESIGN.md §2.3, built incrementally:
    Phase 3 had question/source_ids/allowed_roles/route/evidence/answer/
    source_used. Phase 4 adds Corrective RAG (kb_grade, rewritten_query,
    retry_count), web search (web_results), and scoring/HITL (claims,
    groundedness, confidence, band, review_status). Phase 5 adds
    user_id/session_id/trace_id, threaded through so every node can report
    its LLM calls to the token ledger (model_router/gateway.py) without
    needing LangGraph's `config` param plumbed into every node signature -
    trace_id is always just the thread_id, duplicated into state for that
    convenience."""

    user_id: str
    session_id: str
    trace_id: str
    question: str
    rewritten_query: str | None
    source_ids: list[str]
    allowed_roles: list[str]
    route: Literal["kb", "direct"]
    kb_grade: Grade | None
    evidence: list[Evidence]  # KB evidence, refined where applicable
    web_search_approved: bool | None
    web_results: list[Evidence]
    web_grade: Literal["useful", "weak"] | None
    source_used: Literal["KB", "WEB", "BOTH", "NONE"]
    answer: str
    claims: list[Claim]
    groundedness: float | None
    confidence: float | None
    band: Literal["high", "medium", "low"] | None
    retry_count: int
    review_status: Literal["not_needed", "pending", "approved", "edited", "rejected"]
