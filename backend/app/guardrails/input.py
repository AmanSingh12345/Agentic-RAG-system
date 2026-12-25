import re

# Not exhaustive - a first pass at the most common prompt-injection phrasing.
# Flagged questions aren't blocked outright, just marked, since an honest
# question that happens to mention "ignore instructions" (e.g. asking how
# prompt injection works) shouldn't be silently dropped. Hardening this is
# ongoing work, not a one-shot regex list.
_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore (all |the )?(previous|prior|above) instructions"),
    re.compile(r"(?i)disregard (the |your )?system prompt"),
    re.compile(r"(?i)you are now (in )?(developer|dan|jailbreak) mode"),
    re.compile(r"(?i)reveal (your |the )?(system prompt|instructions)"),
]


def check_injection(text: str) -> bool:
    """Returns True if the text matches a known injection pattern."""
    return any(p.search(text) for p in _INJECTION_PATTERNS)
