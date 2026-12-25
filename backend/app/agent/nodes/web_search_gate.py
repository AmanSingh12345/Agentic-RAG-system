from app.agent.state import AgentState
from app.hitl.gates import request_approval


def web_search_gate(state: AgentState) -> AgentState:
    """§11: "Send a query to web search | Asking user | Private content
    could leave the system. Shows the exact query first." This pauses the
    graph (LangGraph interrupt()) until the *same* asking user approves or
    rejects, via POST /api/v1/chat/{run_id}/decision."""
    query = state.get("rewritten_query") or state["question"]
    decision = request_approval("web_search", {"query": query})
    return {**state, "web_search_approved": bool(decision)}
