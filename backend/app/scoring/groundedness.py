import re
from functools import lru_cache

import numpy as np
from sentence_transformers import CrossEncoder

from app.scoring.claims import Claim

NLI_MODEL = "cross-encoder/nli-deberta-v3-base"
BORDERLINE_MARGIN = 0.15  # if top-2 scores are this close, treat as borderline


@lru_cache
def _nli_model() -> CrossEncoder:
    return CrossEncoder(NLI_MODEL)


@lru_cache
def _labels() -> list[str]:
    """Read from the model's own config rather than hardcoding an assumed
    order - verified empirically (model.config.id2label gives
    {0: 'contradiction', 1: 'entailment', 2: 'neutral'} for this model) but
    pulling it live means a different NLI model swapped in later can't
    silently mislabel everything."""
    id2label = _nli_model().model.config.id2label
    return [id2label[i].lower() for i in range(len(id2label))]


def _label_for(logits) -> tuple[str, dict[str, float]]:
    exp = np.exp(logits - np.max(logits))
    probs = exp / exp.sum()
    labels = _labels()
    return labels[int(probs.argmax())], dict(zip(labels, (float(p) for p in probs)))


def classify_entailment(premise: str, hypothesis: str) -> tuple[str, dict[str, float]]:
    """Returns (label, scores) where label is one of contradiction/entailment/
    neutral and scores is the softmax distribution over the model's logits."""
    return _label_for(_nli_model().predict([(premise, hypothesis)])[0])


_LINK_RE = re.compile(r"\[([^\]]*)\](\([^)]*\)|\[[^\]]*\])")
_MARKER_RE = re.compile(r"\s*\[[EW]\d+\]")
_WORD_RE = re.compile(r"[a-z0-9]{3,}")
WINDOW = 3  # sentences or lines per passage
PASSAGES_PER_CLAIM = 6


def _passages(text: str) -> list[str]:
    """Short overlapping passages. The NLI model often calls a claim "neutral"
    against a long block even when one part of the block states it."""
    text = _LINK_RE.sub(r"\1", text)
    units = [u.strip(" #*|-") for u in re.split(r"\n+|(?<=[.!?])\s+", text)]
    units = [u for u in units if u]
    return [" ".join(units[i : i + size]) for size in (1, WINDOW) for i in range(len(units))]


def _closest(claim: str, evidence_by_id: dict[str, str], ids: list[str]) -> list[tuple[str, str]]:
    """The (evidence id, passage) pairs sharing the most words with the claim."""
    words = set(_WORD_RE.findall(claim.lower()))
    pairs = dict.fromkeys((i, p) for i in ids if i in evidence_by_id for p in _passages(evidence_by_id[i]))
    ranked = sorted(pairs, key=lambda pair: len(words & set(_WORD_RE.findall(pair[1].lower()))), reverse=True)
    return ranked[:PASSAGES_PER_CLAIM]


def score_claims(claims: list[Claim], evidence_by_id: dict[str, str]) -> list[Claim]:
    """§8.1: check each claim against passages of its cited evidence, in one
    batch. An uncited claim is checked against all the evidence, and gets a
    citation only if a passage entails it."""
    texts = [_MARKER_RE.sub("", c["text"]).strip() for c in claims]
    candidates = [
        _closest(text, evidence_by_id, c["evidence_ids"] or list(evidence_by_id)) if text else []
        for c, text in zip(claims, texts)
    ]
    pairs = [(passage, text) for text, found in zip(texts, candidates) for _, passage in found]
    logits = iter(_nli_model().predict(pairs) if pairs else [])

    scored: list[Claim] = []
    for claim, found in zip(claims, candidates):
        verdict, evidence_ids, contradicted = "not_supported", claim["evidence_ids"], False
        best = 0.0
        for evidence_id, _ in found:
            label, probs = _label_for(next(logits))
            top = sorted(probs.values(), reverse=True)
            borderline = len(top) > 1 and (top[0] - top[1]) < BORDERLINE_MARGIN
            if label == "entailment" and not borderline and top[0] > best:
                best, verdict = top[0], "supported"
                evidence_ids = claim["evidence_ids"] or [evidence_id]
            elif label == "contradiction" and claim["evidence_ids"]:
                contradicted = True
        if verdict != "supported" and contradicted:
            verdict = "contradicted"
        scored.append({**claim, "verdict": verdict, "evidence_ids": evidence_ids})
    return scored


def groundedness_score(claims: list[Claim]) -> float:
    if not claims:
        return 1.0  # no factual claims (e.g. a greeting) - §8.3: shown as N/A by the caller, not 0
    supported = sum(1 for c in claims if c["verdict"] == "supported")
    return supported / len(claims)


def has_contradiction(claims: list[Claim]) -> bool:
    """§8.1: "A contradicted claim forces human review whatever the score.\""""
    return any(c["verdict"] == "contradicted" for c in claims)
