from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user, require_role
from app.db.models import Role, User
from app.db.session import get_db
from app.schemas.usage import MyUsageResponse, UsageSummaryResponse
from app.token_usage.budgets import check_budget
from app.token_usage.reports import usage_for_user, usage_summary

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("/me", response_model=MyUsageResponse)
async def my_usage(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MyUsageResponse:
    """§12.2: GET /api/v1/usage/me."""
    totals = await usage_for_user(db, user.id)
    budget = check_budget(user.id)
    return MyUsageResponse(
        **totals,
        budget_level=budget.level,
        daily_used=budget.daily_used,
        daily_limit=budget.daily_limit,
        monthly_used=budget.monthly_used,
        monthly_limit=budget.monthly_limit,
    )


@router.get("/summary", response_model=UsageSummaryResponse)
async def summary(
    admin: User = Depends(require_role(Role.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> UsageSummaryResponse:
    """§12.2: GET /api/v1/usage/summary (admin)."""
    return UsageSummaryResponse(**await usage_summary(db))
