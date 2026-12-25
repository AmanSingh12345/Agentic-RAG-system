import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ReviewItem, ReviewItemStatus

# Writing a new review item happens inside agent/nodes/review_gate.py via
# plain sync psycopg, not here - see that module's docstring for why (mixing
# asyncpg connections across the event loops/threads a LangGraph node may
# run on corrupts their state). This module stays the read/resolve side,
# used only by the ordinary async FastAPI endpoints in api/v1/reviews.py.


async def list_pending(db: AsyncSession) -> list[ReviewItem]:
    result = await db.scalars(
        select(ReviewItem)
        .where(ReviewItem.status == ReviewItemStatus.PENDING)
        .order_by(ReviewItem.created_at)
    )
    return list(result.all())


async def get_review_item(db: AsyncSession, item_id: uuid.UUID) -> ReviewItem | None:
    return await db.get(ReviewItem, item_id)


async def mark_resolved(
    db: AsyncSession,
    item: ReviewItem,
    *,
    status: ReviewItemStatus,
    final_answer: str | None,
    reviewed_by: uuid.UUID,
) -> ReviewItem:
    item.status = status
    item.final_answer = final_answer
    item.reviewed_by = reviewed_by
    await db.commit()
    await db.refresh(item)
    return item
