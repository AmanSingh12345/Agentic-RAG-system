from app.agent.state import AgentState
from app.rag_pipeline.corrective.grader import normalized_score
from app.scoring.claims import split_claims
from app.scoring.confidence import band_for, confidence_score
from app.scoring.groundedness import groundedness_score, score_claims


def score_node(state: AgentState) -> AgentState:
    """§8: splits the answer into claims, checks each against its cited
    evidence with the NLI model, then computes groundedness/confidence/band.
    Skipped entirely for the "direct" route (greetings etc.) - there are no
    factual claims to score, so the API layer reports these as the
    §8.3-mandated N/A rather than a made-up number."""
    evidence = state["evidence"]
    claims = split_claims(state["answer"])

    evidence_by_id = {e["id"]: e["text"] for e in evidence}
    scored_claims = score_claims(claims, evidence_by_id)

    groundedness = groundedness_score(scored_claims)
    top_rerank = max((normalized_score(e) for e in evidence), default=0.0)
    cited_evidence_ids = {eid for c in scored_claims for eid in c["evidence_ids"]}
    source_agreement = (len(cited_evidence_ids) / len(evidence)) if evidence else 0.0

    confidence = confidence_score(groundedness, top_rerank, scored_claims, source_agreement)
    band = band_for(confidence, groundedness)

    return {
        **state,
        "claims": scored_claims,
        "groundedness": groundedness,
        "confidence": confidence,
        "band": band,
    }
