import math
import re
from typing import Literal

from app.model_router.gateway import call_llm
from app.model_router.scorer import TaskSignals

Grade = Literal["correct", "ambiguous", "incorrect"]

CORRECT_THRESHOLD = 0.70
INCORRECT_THRESHOLD = 0.30

_LLM_GRADER_SYSTEM = (
    "You judge whether a text snippet is relevant to a question. "
    'Reply with exactly one word: "yes" or "no". Nothing else.'
)


_OVERVIEW_RE = re.compile(
    r"\b(what is|what's|describe|summari[sz]e|explain|overview of|purpose of)\b.*\b(this|the) (repo|repository|project|codebase)\b",
    re.I,
)


def is_overview(question: str) -> bool:
    """Broad "what is this repo about" questions, which relevance scores rate poorly."""
    return bool(_OVERVIEW_RE.search(question))


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def normalized_score(item: dict) -> float:
    """The cross-encoder's raw score is an unbounded logit, not the [0,1]
    probability §5's thresholds assume - sigmoid maps it into that range."""
    return sigmoid(item["score"])


def _llm_confirms_relevance(question: str, item: dict, llm_context: dict) -> bool:
    user = f"Question: {question}\n\nSnippet:\n{item.get('text', '')[:1000]}\n\nIs the snippet relevant to the question?"
    reply = call_llm(
        _LLM_GRADER_SYSTEM, user, node="grade", signals=TaskSignals(), **llm_context
    ).strip().lower()
    return reply.startswith("y")


def grade(question: str, items: list[dict], llm_context: dict) -> Grade:
    """§5's KB grading table, operating on Evidence-shaped dicts (each must
    have 'score' and 'text' keys). `llm_context` is {user_id, session_id,
    trace_id} - threaded through for the token ledger (§10), only actually
    used when the LLM grader fires (the ambiguous band).

    - Correct (>=0.70): refine and answer from KB only, no web search.
    - Ambiguous (0.30-0.70, LLM-confirmed relevant): refined KB strips
      *plus* an (approved) web search - genuinely a third outcome, not a
      stepping stone to "correct".
    - Incorrect (<0.30, or ambiguous-range but the LLM grader rejects it):
      discard, rewrite the query, web search only.
    """
    if not items:
        return "incorrect"

    if is_overview(question) and any("readme" in i.get("path", "").lower() for i in items):
        return "correct"

    best_score = max(normalized_score(i) for i in items)

    if best_score >= CORRECT_THRESHOLD:
        return "correct"
    if best_score < INCORRECT_THRESHOLD:
        return "incorrect"

    best_item = max(items, key=normalized_score)
    return "ambiguous" if _llm_confirms_relevance(question, best_item, llm_context) else "incorrect"
