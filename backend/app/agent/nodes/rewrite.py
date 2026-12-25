from app.agent.state import AgentState
from app.rag_pipeline.corrective.rewriter import rewrite_query


def rewrite_node(state: AgentState) -> AgentState:
    llm_context = {
        "user_id": state["user_id"],
        "session_id": state["session_id"],
        "trace_id": state["trace_id"],
    }
    new_query = rewrite_query(state.get("rewritten_query") or state["question"], llm_context)
    return {**state, "rewritten_query": new_query, "retry_count": state["retry_count"] + 1}
