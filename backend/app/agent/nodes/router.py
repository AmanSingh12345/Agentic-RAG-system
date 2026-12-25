import re

from app.agent.state import AgentState

# Rule-based, no LLM call - §9's "Small tier: route, grade, rewrite" is meant
# to be cheap, and a short regex check is cheaper still for this binary case.
_GREETING_RE = re.compile(
    r"^\s*(hi|hello|hey|thanks|thank you|good (morning|afternoon|evening))[!.?]*\s*$",
    re.IGNORECASE,
)


def route(state: AgentState) -> AgentState:
    question = state["question"].strip()
    if not question or _GREETING_RE.match(question):
        return {**state, "route": "direct"}
    return {**state, "route": "kb"}
