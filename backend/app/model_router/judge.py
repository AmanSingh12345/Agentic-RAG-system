"""Decides whether a question needs the larger model. Obvious cases are settled
by rule; the rest are judged by the small model."""
import re

_COMPLEX_RE = re.compile(r"\b(why|compare|comparison|difference|design|trade-?offs?|step by step|architecture)\b", re.I)
_SYSTEM = (
    "Classify the question. Reply with one word only: SIMPLE (asks for a fact, definition or summary) "
    "or COMPLEX (needs comparing, reasoning about causes, or several steps)."
)


def is_complex(question: str, llm_context: dict) -> bool:
    from app.model_router.gateway import call_llm
    from app.model_router.scorer import TaskSignals

    if _COMPLEX_RE.search(question):
        return True
    reply = call_llm(_SYSTEM, question, node="judge", signals=TaskSignals(), **llm_context)
    return reply.strip().upper().startswith("COMPLEX")
