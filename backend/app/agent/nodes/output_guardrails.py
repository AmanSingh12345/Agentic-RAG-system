from app.agent.state import AgentState
from app.guardrails.secrets import redact
from app.privacy.pii_masker import mask


def output_guardrails_node(state: AgentState) -> AgentState:
    """§12.3: "PII redaction before logging and before any external call" /
    §21: "Output: groundedness threshold, PII and secret leakage, citation
    required." The groundedness-threshold and citation-required checks are
    already enforced upstream (score_node + review_gate); this is the last
    line of defense for PII/secrets the LLM might echo back from evidence
    text into its own answer."""
    redacted, _ = redact(state["answer"])
    masked = mask(redacted)
    return {**state, "answer": masked}
