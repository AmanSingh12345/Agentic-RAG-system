import re
from dataclasses import dataclass

# Common high-confidence secret patterns. Intentionally conservative (fewer
# false positives) over exhaustive - per AGENTIC_RAG_DESIGN.md §6.1, a hit
# means the chunk is excluded or redacted before embedding, never silently
# left in.
_PATTERNS: dict[str, re.Pattern] = {
    "aws_access_key_id": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "aws_secret_access_key": re.compile(
        r"(?i)aws_secret_access_key\s*[:=]\s*['\"]?([A-Za-z0-9/+=]{40})['\"]?"
    ),
    "github_token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "slack_token": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    "private_key_block": re.compile(
        r"-----BEGIN (RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----"
    ),
    "generic_api_key_assignment": re.compile(
        r"(?i)\b(api[_-]?key|secret|token|password)\b\s*[:=]\s*['\"][A-Za-z0-9_\-/+]{16,}['\"]"
    ),
}


@dataclass
class SecretHit:
    kind: str
    start: int
    end: int


def scan(text: str) -> list[SecretHit]:
    hits: list[SecretHit] = []
    for kind, pattern in _PATTERNS.items():
        for m in pattern.finditer(text):
            hits.append(SecretHit(kind=kind, start=m.start(), end=m.end()))
    return hits


def redact(text: str) -> tuple[str, list[SecretHit]]:
    """Replaces every match with a fixed-width placeholder. Returns the
    redacted text and what was found, for logging/audit - never the secret
    value itself."""
    hits = scan(text)
    if not hits:
        return text, hits

    hits.sort(key=lambda h: h.start)
    out: list[str] = []
    cursor = 0
    for hit in hits:
        if hit.start < cursor:
            continue  # overlapping match, already covered
        out.append(text[cursor : hit.start])
        out.append(f"<REDACTED_{hit.kind.upper()}>")
        cursor = hit.end
    out.append(text[cursor:])
    return "".join(out), hits
