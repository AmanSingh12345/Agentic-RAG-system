# Risk register

§21, Annex A.5: "Impact assessment | Risk register file | A completed impact assessment [still
needed from your organisation]." This is a starting register of risks this build's own code and
testing surfaced - not a completed organisational impact assessment, which needs people and context
this codebase doesn't have.

| # | Risk | Likelihood | Impact | Mitigation (current) | Status |
|---|---|---|---|---|---|
| 1 | Small local LLM (qwen2.5:0.5b) answers without citing evidence, producing an ungrounded claim | Observed directly (see Phase 4 testing notes) | Medium - wrong info presented as answered | `scoring/groundedness.py` scores an uncited claim as unsupported, routing it to human review | Mitigated, not eliminated |
| 2 | PII/NER false positives mask non-sensitive text (e.g. a product name read as a person) | Observed directly ("Widget Factory" → `<PERSON_1>` in Phase 2 testing) | Low - degrades answer readability, not a safety issue | None beyond the default Presidio recognisers | Open - needs custom recognisers per §19 |
| 3 | Reviewer or asking-user approval queues grow unbounded (no retention/archival policy) | Medium (any sustained usage) | Low/Medium - storage growth, slower queries over time | None | Open (see `guardrails/policy.yaml`'s `data_retention` section) |
| 4 | Web search (SearXNG) can return low-quality or biased sources; no source-credibility scoring | Medium | Medium - confidently wrong "WEB" answers | Grading on relevance only (`agent/nodes/web_search.py`), not source credibility; human-approval gate before search happens at all | Open |
| 5 | Prompt-injection check is a small, non-exhaustive regex list | High (attackers adapt quickly) | Medium | `guardrails/input.py`, explicitly documented as non-exhaustive | Open - needs a real classifier, not regex |
| 6 | GitHub connector fetches and indexes whatever a human approves - no automated malware/secret scan beyond regex | Low-Medium | Medium - a cleverly obfuscated secret could slip the regex scanner | `guardrails/secrets.py`, regex-based only | Open - a real scanner (e.g. gitleaks) was not wired in (see §6.1) |
| 7 | Single local LLM for every model_router tier means no actual quality/cost tradeoff exists yet | High (by design, for now) | Low (functional, not a safety risk) | `model_router/tiers.yaml` isolates the swap to one file | Open - add a real second/third tier model |
| 8 | No data retention or deletion policy for `token_usage`/`review_items` (may contain PII-adjacent content: user questions, draft answers) | High (nothing implemented) | Medium - a privacy/compliance exposure the longer the system runs | None | Open |

This register should be reviewed whenever a new connector, model, or HITL gate is added - the table
above reflects what existed as of Phase 6 of this build, not a point-in-time audit by a security or
compliance team.
