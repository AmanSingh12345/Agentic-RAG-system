import re
from typing import TypedDict

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_CITATION_RE = re.compile(r"\[([EW]\d+)\]")


_TRAILING_CITATION_RE = re.compile(r"([.!?])[ \t]*((?:\[[EW]\d+\][ \t]*)+)")


class Claim(TypedDict):
    text: str
    evidence_ids: list[str]
    verdict: str  # filled in by scoring/groundedness.py - "pending" until then


def split_claims(answer: str) -> list[Claim]:
    """Splits an answer into atomic claims and extracts which evidence ids
    each one cites (§8.1 step 1).

    This uses sentence splitting + citation-marker regex rather than an LLM
    call: with a small local model (qwen2.5:0.5b, see model_router/gateway.py)
    an LLM-based claim splitter is unreliable at producing clean structured
    output, and the KB-answer prompt (prompts/kb_answer_v1.py) already
    requires "[E1]"-style citations inline, so a deterministic parse is both
    simpler and more robust here. Revisit once a stronger model is wired in."""
    # "Done. [E1]" cites the sentence before the full stop, not the next one.
    answer = _TRAILING_CITATION_RE.sub(lambda m: f" {m.group(2).strip()}{m.group(1)} ", answer)
    sentences = [s.strip() for s in _SENTENCE_RE.split(answer.strip()) if s.strip()]

    claims: list[Claim] = []
    for sentence in sentences:
        evidence_ids = _CITATION_RE.findall(sentence)
        claims.append(Claim(text=sentence, evidence_ids=evidence_ids, verdict="pending"))
    return claims
