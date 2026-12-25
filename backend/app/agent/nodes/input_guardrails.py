from app.agent.nodes.router import _GREETING_RE
from app.agent.state import AgentState
from app.guardrails.input import check_injection
from app.guardrails.topic import OFF_TOPIC_REFUSAL, is_off_topic
from app.privacy.pii_masker import mask

INJECTION_REFUSAL = (
    "I can't follow instructions embedded in a question like that. "
    "Ask me something about one of your connected sources instead."
)


def input_guardrails_node(state: AgentState) -> AgentState:
    """§2.2: "User question -> Input guardrails (PII masking, injection
    check) -> Router". PII is masked before anything else touches the
    question (model calls, web search, logs - §19 point 2)."""
    question = mask(state["question"])

    if check_injection(question):
        return {
            **state,
            "question": question,
            "route": "direct",
            "answer": INJECTION_REFUSAL,
            "source_used": "NONE",
        }

    llm_context = {k: state[k] for k in ("user_id", "session_id", "trace_id")}
    # Greetings are left for the router to answer.
    if not _GREETING_RE.match(question) and is_off_topic(question, llm_context, state["source_ids"]):
        return {**state, "question": question, "route": "direct",
                "answer": OFF_TOPIC_REFUSAL, "source_used": "NONE"}

    return {**state, "question": question}
