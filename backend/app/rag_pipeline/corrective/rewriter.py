from app.model_router.gateway import call_llm
from app.model_router.scorer import TaskSignals

_SYSTEM = (
    "You rewrite search queries to improve retrieval from a code/document search index. "
    "Reply with ONLY the rewritten query, one line, no explanation, no quotes."
)


def rewrite_query(original_question: str, llm_context: dict) -> str:
    """§2.2's "Rewrite query once" node, used when the KB grade is Incorrect
    or a web-search result comes back weak. `llm_context` is {user_id,
    session_id, trace_id} for the token ledger (§10)."""
    rewritten = call_llm(
        _SYSTEM, original_question, node="rewrite", signals=TaskSignals(), **llm_context
    ).strip().strip('"')
    return rewritten or original_question
