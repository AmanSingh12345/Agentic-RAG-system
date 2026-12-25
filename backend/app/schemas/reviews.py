from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.db.models import ReviewItemStatus


class ReviewItemResponse(BaseModel):
    id: UUID
    thread_id: str
    question: str
    draft_answer: str
    evidence: list[dict]
    confidence: float | None
    groundedness: float | None
    reason: str
    status: ReviewItemStatus
    final_answer: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ReviewDecisionRequest(BaseModel):
    decision: Literal["approved", "edited", "rejected"]
    final_answer: str | None = None
