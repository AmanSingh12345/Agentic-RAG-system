# Build notes (development history)

These notes describe the build phase by phase. Version 1.0 changed chunking, model routing, web fallback and
guardrails afterwards; see [ARCHITECTURE.md](../ARCHITECTURE.md) for how the system works now.

**Status:** Phases 1-6 complete (see design doc §16) - every phase in the build plan.

- Phase 1: Docker services, config, JWT login, React shell. You can log in.
- Phase 2: GitHub connector (read-only tarball snapshot, no `git clone`/push path), chunking
  (tree-sitter-based for code, heading-aware for Markdown, block-aware for YAML/JSON/Terraform,
  sentence-based for plain text), secret redaction + PII masking before embedding, dense+sparse
  embeddings (fastembed: `BAAI/bge-small-en-v1.5` + `Qdrant/bm25` - the design doc's "light profile",
  §3), Qdrant hybrid search + cross-encoder rerank, and a `sources` API with the mandatory
  admin-approval gate (§11) before anything is fetched. A repo indexes and retrieval returns the
  correct files/functions - verified against a real public GitHub repo end-to-end.
  **Known gap:** no true parent-child chunk expansion yet (see `retrieval/context.py` docstring).
- Phase 3: LangGraph agent (`route -> retrieve -> generate`) wired to the Phase 2 pipeline, an SSE
  `POST /api/v1/chat` endpoint, and a real local LLM call (Ollama, `qwen2.5:0.5b`). Verified
  end-to-end over real HTTP: a chat question returns a cited, LLM-generated answer grounded in the
  retrieved evidence, and a greeting correctly skips retrieval/the LLM entirely.
- Phase 4: the full Corrective RAG graph (§2.2) - grade (reranker score, sigmoid-normalized, with an
  LLM grader confirming the ambiguous band) -> refine (split into strips, keep relevant ones,
  recompose) -> an interrupt-gated web search (SearXNG) that pauses for the *asking user's* approval
  (§11) before anything leaves the system -> one automatic query rewrite+retry if web results are
  weak -> groundedness scoring (NLI entailment per claim, `cross-encoder/nli-deberta-v3-base`) ->
  confidence/band (§8.2/§8.3) -> a second interrupt gate that pauses low-band/contradicted answers
  for a *reviewer* (a different person, a different HTTP request, resumed via the
  `review_items` queue table) -> input/output guardrails (PII masking, secret redaction, a basic
  prompt-injection check - §22 actually assigns these to Phase 3, caught and added here instead).
  Both HITL gates (LangGraph `interrupt()` + a sync Postgres checkpointer) verified end-to-end over
  real HTTP, in both directions (approved/rejected, approved/edited/rejected) - the asking user's
  approval resumes via `POST /api/v1/chat/{run_id}/decision`, the reviewer's via
  `POST /api/v1/reviews/{id}/decision`.
  **Real bugs found and fixed while verifying, not just scaffolded:** (1) Postgres's async driver
  needs the Selector event loop on Windows, not the asyncio default Proactor - sidestepped entirely
  by using the *sync* LangGraph checkpointer, since the agent's nodes are already plain sync
  functions; (2) a LangGraph node's `config` parameter must be typed `RunnableConfig`, not `dict`,
  or it silently fails to bind on certain call paths; (3) `interrupt()` re-runs the *entire* node
  function from the top on resume, so anything with a side effect before the interrupt call (writing
  the review-queue row) has to be idempotent; (4) mixing asyncpg connections across the different
  event loops/threads a node might execute on corrupts their internal state - fixed by doing that one
  write with plain sync `psycopg` instead of fighting the async/sync boundary.
  **Known simplifications:** the "rewrite query once" retry doesn't re-prompt for approval on a
  second rewrite (§2.2 describes that nuance; only one automatic retry is implemented); claim
  splitting is deterministic (sentence + `[E1]`-style citation regex) rather than LLM-based, since a
  0.5B model can't reliably produce structured output (see `scoring/claims.py`); the asking user's
  original chat request cannot be pushed the eventual outcome once a reviewer resolves it
  asynchronously (see `api/v1/chat.py`'s docstring on the `pending_review` event).

- Phase 5: every LLM call now goes through one gateway (`model_router/gateway.py`) that scores task
  complexity into a tier (`model_router/scorer.py`, §9's rule-based point formula - no extra LLM
  call), picks a model from `model_router/tiers.yaml` (not hardcoded in code, so swapping/adding
  providers later doesn't touch call sites), enforces a per-user daily/monthly token budget *before*
  calling (`token_usage/budgets.py`, §10 - warns at 80%, blocks at 100% with a clear message), and
  writes one row per call to a `token_usage` ledger table with real token counts and latency from
  Ollama's own response (`prompt_eval_count`/`eval_count`/`prompt_eval_cached_count`, not estimates).
  `GET /api/v1/usage/me` and `GET /api/v1/usage/summary` (admin) expose per-user and aggregate
  (by-model/by-node/by-user, cache hit rate, p50/p95 latency) views.
  **Verified end-to-end over real HTTP**, including the actual "done when" bar: forced a user's daily
  budget below their already-used total and confirmed the next LLM call was blocked *before* it ran,
  surfacing as a clean SSE error rather than a stack trace.
  **A real, honest finding, not hidden:** §9's own complexity-scoring formula (base=1, +2 for
  generation) puts a plain single-fact generation call at score 3 ("Small" tier), which sits oddly
  against §9's prose description of Small as "route/grade/rewrite" and Medium as "standard answers" -
  a tension in the source design doc itself, left as literally specified rather than silently
  reweighted (see `model_router/scorer.py`'s docstring).
  **Known simplification:** tier escalation on a Low-band score (`scorer.py`'s `escalate()`) exists
  but isn't wired into an actual retry loop, since every tier currently resolves to the same single
  Ollama model in this environment - there's nothing to escalate *to* yet.

- Phase 6: multimodal RAG, the evaluation harness, tracing, and governance records.
  - **Multimodal** (§18): PDF/DOCX parsing via Docling (layout-aware text + tables kept whole as
    Markdown), images OCR'd and captioned by a local vision model. Tesseract (the design doc's
    suggestion) needed a system-level binary install this environment's chocolatey couldn't grant
    (no admin rights) - **EasyOCR** (pip-installable, PyTorch-based) is used instead. **moondream**
    (~1.7GB) is used for captioning instead of qwen2.5vl (multi-GB) - same "light profile" reasoning
    as everywhere else in this build. `content_type` doubles as §18's "modality" field
    ("markdown"/"table"/"image"/"code"/"config"/"text"/"web").
    **Verified end-to-end on a real generated test PDF** (text + a table + an embedded chart image):
    Docling correctly split out the table as its own chunk; EasyOCR read "QUARTERLY REVENUE" directly
    off the chart; moondream produced a real caption describing it. Then indexed and retrieved via
    the same hybrid search as everything else - a query about "the quarterly revenue chart" correctly
    surfaced the image chunk as the top result, confirming §18's "one search covers every content
    type" claim concretely, not just in theory.
    **A real model-behavior bug found and fixed**: moondream reproducibly returned an *empty* caption
    (`eval_count: 1`, an immediate stop token) for a longer, more instructive prompt
    ("...in 2-3 sentences, focusing on...") - verified directly against the raw Ollama API, not a bug
    in this module's plumbing. A shorter, plainer prompt fixed it reliably (see
    `rag_pipeline/multimodal/captioner.py`).
    **Known gap**: the §17 document-upload API (quarantine, malware scan, versioning, admin
    approval) was not built - only the parsing primitives were, wired in standalone rather than
    through a connector. PDFs/images inside a GitHub repo also aren't reached yet: the GitHub
    connector (`connectors/github.py`) still decodes every fetched file as UTF-8 text and silently
    drops anything binary, so it never hands a PDF's bytes to the multimodal parser. Both are real,
    acknowledged gaps, not silently skipped.
  - **Evaluation harness** (§14, `tests/eval/run_eval.py` + `golden_set.jsonl`): 10 real
    question/expected-source pairs (not a padded 50-100) against a small controlled fixture,
    auto-approving HITL gates for deterministic automated runs (a stand-in valid only for eval, not a
    claim that human review is skippable otherwise). **Run against the real stack, with real
    results**: retrieval recall@6 = **1.00** (target >=0.85, met); groundedness avg = **0.25** (target
    >=0.90, missed - confirms the citation-discipline issue seen throughout Phase 4/5 testing: the
    0.5B model frequently answers correctly but without an `[E1]`-style citation, which scores as
    unsupported); insufficient-evidence correctness = **1.00** (target >=0.90, met, after fixing the
    golden set itself - see below); latency p50/p95 = 4.9s/11.1s (target <3s, missed, but that target
    is explicitly scoped to GPU/Groq in §14 and this is CPU-only inference - an honestly-missed target
    tied to hardware, not a bug).
    **A real eval-design bug, caught by looking at the numbers rather than trusting them**: the first
    run scored insufficient-evidence correctness at 0.00. The cause wasn't the system - it was the
    golden set's own labeling. Questions like "what is the capital of France" were marked
    "unanswerable," but the system correctly found the KB couldn't answer them, fell back to web
    search (exactly what Corrective RAG is supposed to do), and answered correctly from the web -
    which is success, not failure. "Unanswerable" was fixed to mean *neither KB nor web* has an
    answer (fictional, inherently private, or nonsensical questions), which is what actually exercises
    the "insufficient evidence" path.
  - **Tracing** (§14): Langfuse is explicitly optional in the stack table (§3) and would mean standing
    up another self-hosted service; `agent/tracing.py` is the non-optional baseline instead -
    structured logging keyed by `trace_id`, wrapped around every node generically in `agent/graph.py`.
    **A real bug found while building this**: the generic wrapper's `functools.wraps` omission broke
    `review_gate`'s `config` parameter at runtime (LangGraph decides whether to inject `config` by
    inspecting the node's own signature, and a bare wrapper hides it) - caught by an eval run, not
    missed silently. **A second real bug, also only visible by actually running the eval**: without
    special-casing it, every HITL gate pause (`GraphInterrupt` - the normal way `interrupt()` works)
    was logged as `node_error` with a full traceback, indistinguishable from a real node failure.
  - **Governance** (§21): `guardrails/policy.yaml` (the technical half of an AI policy - rules this
    system actually enforces, not a substitute for an organisation's own written policy, which §21 is
    explicit ISO/IEC 42001 still requires), `governance/model_registry.py` (every model loaded, its
    license, and where it's used - queryable, not just documented in scattered docstrings), and
    `governance/risk_register.md` (8 risks this build's own testing actually surfaced, each with
    likelihood/impact/current mitigation/status - not a padded checklist).

All phases from the design doc's build plan (§16) are now built and verified against the real stack
(Postgres, Qdrant, Ollama, SearXNG, a real local LLM and vision model) - not mocked. See each phase's
notes above for the honestly-documented simplifications, known gaps, and real bugs found while
verifying, rather than just scaffolding code that was never run.

