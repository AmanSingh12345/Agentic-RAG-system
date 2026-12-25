from typing import Literal

from app.scoring.claims import Claim

Band = Literal["high", "medium", "low"]


def confidence_score(
    groundedness: float,
    top_rerank_score: float,
    claims: list[Claim],
    source_agreement: float,
) -> float:
    """§8.2's formula. `top_rerank_score` must already be normalized to
    [0,1] (see corrective/grader.py's sigmoid helper) - the formula assumes
    a 0-1 input, and the raw cross-encoder logit is unbounded."""
    share_with_citation = (
        sum(1 for c in claims if c["evidence_ids"]) / len(claims) if claims else 1.0
    )
    return (
        0.35 * groundedness
        + 0.30 * top_rerank_score
        + 0.20 * share_with_citation
        + 0.15 * source_agreement
    )


def band_for(confidence: float, groundedness: float) -> Band:
    """§8.3's thresholds."""
    if confidence >= 0.80 and groundedness >= 0.90:
        return "high"
    if confidence >= 0.60 and groundedness >= 0.75:
        return "medium"
    return "low"
