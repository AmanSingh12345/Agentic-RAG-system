import re

from app.agent.state import AgentState
from app.model_router.gateway import call_llm
from app.model_router.judge import is_complex
from app.model_router.scorer import TaskSignals
from app.prompts.kb_answer_v2 import SYSTEM_PROMPT, USER_TEMPLATE, render_evidence_block

_CITED_RE = re.compile(r"\[[EW]\d+\]")

INSUFFICIENT_EVIDENCE_MSG = (
    "I don't have enough evidence in the connected sources (or the web) to answer that."
)


def generate(state: AgentState) -> AgentState:
    if state["route"] == "direct":
        return {
            **state,
            "answer": "Hi! Ask me something about one of your connected sources.",
            "source_used": "NONE",
        }

    kb_evidence = state["evidence"]
    web_evidence = state["web_results"] if state.get("web_grade") == "useful" else []
    if state.get("kb_grade") == "incorrect" and web_evidence:
        kb_evidence = []  # weak matches are only a fallback
    all_evidence = kb_evidence + web_evidence

    if not all_evidence:
        return {**state, "answer": INSUFFICIENT_EVIDENCE_MSG, "source_used": "NONE"}

    source_used = "BOTH" if (kb_evidence and web_evidence) else ("KB" if kb_evidence else "WEB")

    user_prompt = USER_TEMPLATE.format(
        question=state["question"], evidence_block=render_evidence_block(all_evidence)
    )
    context_tokens = len(user_prompt) // 4  # rough chars-per-token proxy
    llm_context = {k: state[k] for k in ("user_id", "session_id", "trace_id")}
    complex_question = is_complex(state["question"], llm_context)
    answer = call_llm(
        SYSTEM_PROMPT,
        user_prompt,
        user_id=state["user_id"],
        session_id=state["session_id"],
        trace_id=state["trace_id"],
        node="generate",
        signals=TaskSignals(is_generation=True, is_multi_step=complex_question, context_tokens=context_tokens),
    )
    if not complex_question and not _CITED_RE.search(answer):
        # Escalate once (§9): the faster model gave no citation, so retry on the larger one.
        answer = call_llm(
            SYSTEM_PROMPT, user_prompt, node="generate", **llm_context,
            signals=TaskSignals(is_generation=True, is_multi_step=True, context_tokens=context_tokens),
        )
    return {**state, "answer": answer, "source_used": source_used, "evidence": all_evidence}
