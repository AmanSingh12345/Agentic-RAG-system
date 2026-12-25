from functools import lru_cache

from presidio_analyzer import AnalyzerEngine
from presidio_analyzer.nlp_engine import NlpEngineProvider

# Entity types we actively mask. Presidio ships recognizers for all of these
# out of the box (including the India-specific ones) - see
# AGENTIC_RAG_DESIGN.md §19.
_ENTITIES = [
    "PERSON",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "IN_AADHAAR",
    "IN_PAN",
    "IN_PASSPORT",
    "US_SSN",
    "CREDIT_CARD",
    "IBAN_CODE",
]

_LABELS = {
    "PERSON": "PERSON",
    "EMAIL_ADDRESS": "EMAIL",
    "PHONE_NUMBER": "PHONE",
    "IN_AADHAAR": "IN_AADHAAR",
    "IN_PAN": "IN_PAN",
    "IN_PASSPORT": "PASSPORT",
    "US_SSN": "SSN",
    "CREDIT_CARD": "CARD",
    "IBAN_CODE": "ACCOUNT",
}


@lru_cache
def _get_analyzer() -> AnalyzerEngine:
    provider = NlpEngineProvider(
        nlp_configuration={
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
        }
    )
    return AnalyzerEngine(nlp_engine=provider.create_engine())


def mask(text: str, language: str = "en", keep_heading_names: bool = False) -> str:
    """Replaces detected PII with placeholders consistent within this call,
    e.g. the same email always becomes the same <EMAIL_1>. No reverse
    mapping is persisted, per AGENTIC_RAG_DESIGN.md §19."""
    if not text.strip():
        return text

    analyzer = _get_analyzer()
    results = analyzer.analyze(text=text, entities=_ENTITIES, language=language)
    if not results:
        return text

    results.sort(key=lambda r: r.start)

    seen: dict[tuple[str, str], str] = {}
    counters: dict[str, int] = {}
    out: list[str] = []
    cursor = 0

    for r in results:
        if r.start < cursor:
            continue  # overlapping with a previous (higher-confidence first) match
        # Titles such as "# Argo CD Example Apps" are routinely mistaken for names.
        if keep_heading_names and r.entity_type == "PERSON" and text.startswith("#", text.rfind("\n", 0, r.start) + 1):
            continue
        original_value = text[r.start : r.end]
        label = _LABELS.get(r.entity_type, r.entity_type)
        key = (label, original_value)
        if key not in seen:
            counters[label] = counters.get(label, 0) + 1
            seen[key] = f"<{label}_{counters[label]}>"

        out.append(text[cursor : r.start])
        out.append(seen[key])
        cursor = r.end

    out.append(text[cursor:])
    return "".join(out)
