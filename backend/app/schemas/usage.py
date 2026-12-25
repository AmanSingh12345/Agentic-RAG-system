from pydantic import BaseModel


class MyUsageResponse(BaseModel):
    calls: int
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    estimated_cost: float
    period_days: int
    budget_level: str
    daily_used: int
    daily_limit: int
    monthly_used: int
    monthly_limit: int


class UsageSummaryResponse(BaseModel):
    period_days: int
    total_calls: int
    cache_hit_rate: float
    latency_p50_ms: float | None
    latency_p95_ms: float | None
    by_model: list[dict]
    by_node: list[dict]
    by_user: list[dict]
