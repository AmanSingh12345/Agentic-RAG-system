from app.agent.state import AgentState
from app.rag_pipeline.corrective.grader import is_overview
from app.rag_pipeline.corrective.refiner import refine as refine_text


FALLBACK_CHUNKS = 2


def refine_node(state: AgentState) -> AgentState:
    """§5: relevant grades get refined into strips. A weak grade keeps the best
    chunks as a fallback, used only if the web search adds nothing."""
    query = state.get("rewritten_query") or state["question"]
    fallback = state["evidence"][:FALLBACK_CHUNKS]
    if state["kb_grade"] == "incorrect" or is_overview(query):
        return {**state, "evidence": fallback}

    refined = []
    for item in state["evidence"]:
        new_text = refine_text(query, item)
        if new_text is not None:
            refined.append({**item, "text": new_text})
    return {**state, "evidence": refined or fallback}
