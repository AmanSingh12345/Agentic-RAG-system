from dataclasses import dataclass
from typing import Literal

Tier = Literal["small", "medium", "large"]


@dataclass
class TaskSignals:
    """What each call site knows about its own task - no extra LLM call to
    figure this out, per §9: "computed by rules (no extra LLM call)"."""

    is_generation: bool = False
    is_multi_step: bool = False  # "compare / why / design" style question
    is_code_reasoning: bool = False
    context_tokens: int = 0


def complexity_score(signals: TaskSignals) -> int:
    """§9's point values, taken literally. Note: a plain single-fact
    generation call (base=1, +2 for is_generation, nothing else) scores 3 -
    "Small" tier - which sits oddly against §9's own prose table describing
    Small as "route, grade, rewrite" and Medium as "standard answers,
    formatting". That's a tension in the source design doc itself (the
    point formula and the tier-description table don't quite agree for the
    plain-generation case), not a bug here - left as specified rather than
    silently reweighted."""
    score = 1  # base
    if signals.is_generation:
        score += 2
    if signals.is_multi_step:
        score += 3
    if signals.is_code_reasoning:
        score += 2
    if signals.context_tokens > 4000:
        score += 2
    return min(score, 10)


def tier_for_score(score: int) -> Tier:
    if score <= 3:
        return "small"
    if score <= 6:
        return "medium"
    return "large"


def tier_for(signals: TaskSignals) -> Tier:
    return tier_for_score(complexity_score(signals))


def escalate(tier: Tier) -> Tier:
    """§9: "Escalate once to the next tier when an answer scores in the Low
    band." Large has nowhere further to escalate to."""
    return {"small": "medium", "medium": "large", "large": "large"}[tier]
