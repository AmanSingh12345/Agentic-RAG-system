from uuid import UUID

from pydantic import BaseModel


class ChatRequest(BaseModel):
    question: str
    source_ids: list[UUID]


class ChatDecisionRequest(BaseModel):
    approved: bool


class EvidenceItem(BaseModel):
    id: str
    type: str = "KB"
    title: str
    url: str | None = None
    snippet: str
    score: float


class ChatResponse(BaseModel):
    """§8.4's response contract. `band` is null for the "direct" route
    (greetings etc.) since there are no factual claims to score - §8.3:
    shown as N/A, not a made-up number."""

    answer: str
    source_used: str
    confidence: float | None = None
    groundedness: float | None = None
    band: str | None = None
    evidence: list[EvidenceItem]
    claims: list[dict] = []
    review_status: str = "not_needed"
    usage: dict | None = None
    trace_id: str
