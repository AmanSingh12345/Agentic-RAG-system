import re

from app.rag_pipeline.corrective.grader import sigmoid
from app.rag_pipeline.retrieval.rerank import score_texts

STRIP_KEEP_THRESHOLD = 0.50  # normalized (sigmoid) score
CODE_LINES_PER_STRIP = 6
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def _split_into_strips(text: str, content_type: str) -> list[str]:
    if content_type == "code":
        lines = text.splitlines()
        if len(lines) <= CODE_LINES_PER_STRIP:
            return [text]
        signature = lines[0]
        strips = []
        for i in range(1, len(lines), CODE_LINES_PER_STRIP):
            group = lines[i : i + CODE_LINES_PER_STRIP]
            if group:
                strips.append("\n".join([signature, *group]))
        return strips or [text]

    sentences = [s for s in _SENTENCE_RE.split(text) if s.strip()]
    if len(sentences) <= 2:
        return [text]
    # Group sentences in twos/threes, per §5: "a few sentences".
    return [" ".join(sentences[i : i + 3]) for i in range(0, len(sentences), 3)]


def refine(question: str, item: dict) -> str | None:
    """Splits an Evidence item's text into strips, scores each against the
    question, and recomposes from only the relevant ones (§5's
    "Refinement"). Citations still point to the original chunk/line numbers
    - the caller keeps the original item's metadata; this only replaces
    what's shown as evidence text."""
    text = item.get("text", "")
    content_type = item.get("content_type", "text")
    strips = _split_into_strips(text, content_type)

    if len(strips) <= 1:
        return text  # nothing to refine away

    scores = score_texts(question, strips)
    kept = [strip for strip, score in zip(strips, scores) if sigmoid(score) >= STRIP_KEEP_THRESHOLD]

    if not kept:
        return None  # nothing in this chunk survives refinement
    return "\n\n".join(kept)
