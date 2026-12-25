import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from langgraph.types import Command
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.graph import get_graph
from app.api.v1.deps import require_role
from app.db.models import ReviewItemStatus, Role, User
from app.db.session import get_db
from app.hitl.review_queue import get_review_item, list_pending, mark_resolved
from app.schemas.reviews import ReviewDecisionRequest, ReviewItemResponse

router = APIRouter(prefix="/reviews", tags=["reviews"])

_STATUS_FOR_DECISION = {
    "approved": ReviewItemStatus.APPROVED,
    "edited": ReviewItemStatus.EDITED,
    "rejected": ReviewItemStatus.REJECTED,
}


@router.get("", response_model=list[ReviewItemResponse])
async def list_reviews(
    reviewer: User = Depends(require_role(Role.REVIEWER, Role.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> list:
    return await list_pending(db)


@router.get("/{review_id}", response_model=ReviewItemResponse)
async def get_review(
    review_id: uuid.UUID,
    reviewer: User = Depends(require_role(Role.REVIEWER, Role.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    item = await get_review_item(db, review_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Review item not found")
    return item


@router.post("/{review_id}/decision", response_model=ReviewItemResponse)
async def decide_review(
    review_id: uuid.UUID,
    body: ReviewDecisionRequest,
    reviewer: User = Depends(require_role(Role.REVIEWER, Role.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """§11: "Low-band or contradicted answer | Reviewer". Resumes the paused
    agent run (hitl/review_queue.py's thread_id) with the reviewer's
    decision - see agent/nodes/review_gate.py for what each outcome does to
    the final answer."""
    item = await get_review_item(db, review_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Review item not found")
    if item.status != ReviewItemStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=f"Review item is already {item.status.value}")
    if body.decision == "edited" and not body.final_answer:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="final_answer is required when editing")

    resume_payload = {"status": body.decision, "final_answer": body.final_answer}
    config = {"configurable": {"thread_id": item.thread_id}}
    get_graph().invoke(Command(resume=resume_payload), config=config)

    return await mark_resolved(
        db,
        item,
        status=_STATUS_FOR_DECISION[body.decision],
        final_answer=body.final_answer,
        reviewed_by=reviewer.id,
    )
