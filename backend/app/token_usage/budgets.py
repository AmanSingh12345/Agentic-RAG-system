import uuid
from dataclasses import dataclass
from typing import Literal

from psycopg.rows import tuple_row

from app.core.config import get_settings
from app.db.pool import get_pool

BudgetLevel = Literal["ok", "warn", "blocked"]


class BudgetExceededError(Exception):
    pass


@dataclass
class BudgetStatus:
    level: BudgetLevel
    daily_used: int
    daily_limit: int
    monthly_used: int
    monthly_limit: int


def check_budget(user_id: uuid.UUID) -> BudgetStatus:
    """§10: "Warn at 80%, block at 100% with a clear message." Plain sync
    psycopg for the same cross-thread/event-loop reason as ledger.py - this
    runs inside model_router/gateway.py, called from LangGraph nodes."""
    settings = get_settings()
    with get_pool().connection() as conn:
        with conn.cursor(row_factory=tuple_row) as cur:
            cur.execute(
                """
                SELECT
                    COALESCE(SUM(input_tokens + output_tokens)
                        FILTER (WHERE timestamp >= date_trunc('day', now())), 0) AS daily,
                    COALESCE(SUM(input_tokens + output_tokens)
                        FILTER (WHERE timestamp >= date_trunc('month', now())), 0) AS monthly
                FROM token_usage
                WHERE user_id = %s
                """,
                (user_id,),
            )
            daily_used, monthly_used = cur.fetchone()

    daily_limit = settings.daily_token_budget_per_user
    monthly_limit = settings.monthly_token_budget_per_user

    if daily_used >= daily_limit or monthly_used >= monthly_limit:
        level: BudgetLevel = "blocked"
    elif daily_used >= 0.8 * daily_limit or monthly_used >= 0.8 * monthly_limit:
        level = "warn"
    else:
        level = "ok"

    return BudgetStatus(
        level=level,
        daily_used=daily_used,
        daily_limit=daily_limit,
        monthly_used=monthly_used,
        monthly_limit=monthly_limit,
    )


def enforce_budget(user_id: uuid.UUID) -> BudgetStatus:
    status = check_budget(user_id)
    if status.level == "blocked":
        raise BudgetExceededError(
            f"Token budget exceeded: {status.daily_used}/{status.daily_limit} today, "
            f"{status.monthly_used}/{status.monthly_limit} this month."
        )
    return status
