import functools
import re
from typing import Callable

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, StateGraph

from app.agent.nodes.generate import INSUFFICIENT_EVIDENCE_MSG, generate
from app.agent.nodes.grade import grade_node
from app.agent.nodes.input_guardrails import input_guardrails_node
from app.agent.nodes.output_guardrails import output_guardrails_node
from app.agent.nodes.refine import refine_node
from app.agent.nodes.retrieve import retrieve
from app.agent.nodes.review_gate import review_gate
from app.agent.nodes.router import route
from app.agent.nodes.rewrite import rewrite_node
from app.agent.nodes.score import score_node
from app.agent.nodes.web_search import grade_web_node, web_search_node
from app.agent.nodes.web_search_gate import web_search_gate
from app.agent.state import AgentState
from app.agent.tracing import trace_node

MAX_REWRITE_RETRIES = 1  # §2.2: "Rewrite query once"

_compiled_graph = None


def _traced(name: str, fn: Callable) -> Callable:
    """Wraps every node with tracing (§14) in one place, rather than
    repeating a context manager in each node file.

    @functools.wraps is not just tidiness here: LangGraph decides whether to
    pass a node a `config` argument (e.g. review_gate's RunnableConfig, for
    the thread_id) by inspecting the node callable's own signature. A bare
    `def wrapper(state, *args, **kwargs)` hides that signature and broke
    review_gate at runtime (verified directly - TypeError: review_gate()
    missing 1 required positional argument). functools.wraps sets
    `__wrapped__`, which inspect.signature() follows automatically, so
    LangGraph still sees the real signature through the wrapper."""

    @functools.wraps(fn)
    def wrapper(state: AgentState, *args, **kwargs):
        with trace_node(state["trace_id"], name):
            return fn(state, *args, **kwargs)

    return wrapper


def _after_input_guardrails(state: AgentState) -> str:
    return "blocked" if state["answer"] else "continue"


def _route_decision(state: AgentState) -> str:
    return "retrieve" if state["route"] == "kb" else "generate"


def _after_grade(state: AgentState) -> str:
    # §5: Correct answers from KB alone, no web search. Ambiguous/Incorrect
    # both need an (approved) web search.
    return "generate" if state["kb_grade"] == "correct" else "web_search_gate"


def _after_web_search_gate(state: AgentState) -> str:
    return "web_search" if state["web_search_approved"] else "generate"


def _after_grade_web(state: AgentState) -> str:
    if state["web_grade"] == "useful":
        return "generate"
    if state["retry_count"] < MAX_REWRITE_RETRIES:
        return "rewrite"
    return "generate"  # retried once already, use whatever KB strips exist (or insufficient)


_NO_ANSWER_RE = re.compile(r"(evidence|context) (does not|doesn't) (contain|support|mention|provide)|not enough evidence", re.I)


def _after_generate(state: AgentState) -> str:
    if state["route"] != "kb":
        return "output_guardrails"
    if state["answer"] == INSUFFICIENT_EVIDENCE_MSG or _NO_ANSWER_RE.search(state["answer"]):
        # Not answered from the sources: offer the web once. A "don't know" needs no reviewer.
        return "web_search_gate" if state["web_search_approved"] is None else "output_guardrails"
    return "score"


def _after_score(state: AgentState) -> str:
    has_contradiction = any(c["verdict"] == "contradicted" for c in state["claims"])
    return "review_gate" if (state["band"] == "low" or has_contradiction) else "output_guardrails"


def build_graph(checkpointer: BaseCheckpointSaver | None):
    """§2.2's Corrective RAG flow (simplified where noted in each node's
    docstring). `checkpointer` must be set for the HITL gates (web_search_gate,
    review_gate) to actually pause/resume across requests - without one,
    interrupt() still works within a single .invoke() call but state is lost
    on return, so there's nothing to resume."""
    graph = StateGraph(AgentState)
    graph.add_node("input_guardrails", _traced("input_guardrails", input_guardrails_node))
    graph.add_node("route", _traced("route", route))
    graph.add_node("retrieve", _traced("retrieve", retrieve))
    graph.add_node("grade", _traced("grade", grade_node))
    graph.add_node("refine", _traced("refine", refine_node))
    graph.add_node("web_search_gate", _traced("web_search_gate", web_search_gate))
    graph.add_node("web_search", _traced("web_search", web_search_node))
    graph.add_node("grade_web", _traced("grade_web", grade_web_node))
    graph.add_node("rewrite", _traced("rewrite", rewrite_node))
    graph.add_node("generate", _traced("generate", generate))
    graph.add_node("score", _traced("score", score_node))
    graph.add_node("review_gate", _traced("review_gate", review_gate))
    graph.add_node("output_guardrails", _traced("output_guardrails", output_guardrails_node))

    graph.set_entry_point("input_guardrails")
    graph.add_conditional_edges(
        "input_guardrails", _after_input_guardrails, {"blocked": "output_guardrails", "continue": "route"}
    )
    graph.add_conditional_edges("route", _route_decision, {"retrieve": "retrieve", "generate": "generate"})
    graph.add_edge("retrieve", "grade")
    graph.add_edge("grade", "refine")
    graph.add_conditional_edges(
        "refine", _after_grade, {"generate": "generate", "web_search_gate": "web_search_gate"}
    )
    graph.add_conditional_edges(
        "web_search_gate", _after_web_search_gate, {"web_search": "web_search", "generate": "generate"}
    )
    graph.add_edge("web_search", "grade_web")
    graph.add_conditional_edges(
        "grade_web", _after_grade_web, {"generate": "generate", "rewrite": "rewrite"}
    )
    graph.add_edge("rewrite", "retrieve")
    graph.add_conditional_edges(
        "generate",
        _after_generate,
        {"score": "score", "output_guardrails": "output_guardrails", "web_search_gate": "web_search_gate"},
   
    )
    graph.add_conditional_edges(
        "score", _after_score, {"review_gate": "review_gate", "output_guardrails": "output_guardrails"}
    )
    graph.add_edge("review_gate", "output_guardrails")
    graph.add_edge("output_guardrails", END)

    return graph.compile(checkpointer=checkpointer)


def init_graph(checkpointer: BaseCheckpointSaver) -> None:
    global _compiled_graph
    _compiled_graph = build_graph(checkpointer)


def get_graph():
    if _compiled_graph is None:
        raise RuntimeError("agent graph not initialized - call init_graph() from the app lifespan first")
    return _compiled_graph


def initial_state(
    question: str,
    source_ids: list[str],
    allowed_roles: list[str],
    *,
    user_id: str,
    session_id: str,
    trace_id: str,
) -> AgentState:
    return {
        "user_id": user_id,
        "session_id": session_id,
        "trace_id": trace_id,
        "question": question,
        "rewritten_query": None,
        "source_ids": source_ids,
        "allowed_roles": allowed_roles,
        "route": "kb",
        "kb_grade": None,
        "evidence": [],
        "web_search_approved": None,
        "web_results": [],
        "web_grade": None,
        "source_used": "NONE",
        "answer": "",
        "claims": [],
        "groundedness": None,
        "confidence": None,
        "band": None,
        "retry_count": 0,
        "review_status": "not_needed",
    }
