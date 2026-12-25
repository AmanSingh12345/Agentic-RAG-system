from app.agent.state import AgentState
from app.rag_pipeline.corrective.grader import grade as grade_evidence


def grade_node(state: AgentState) -> AgentState:
    query = state.get("rewritten_query") or state["question"]
    llm_context = {
        "user_id": state["user_id"],
        "session_id": state["session_id"],
        "trace_id": state["trace_id"],
    }
    result = grade_evidence(query, state["evidence"], llm_context)
    return {**state, "kb_grade": result}
