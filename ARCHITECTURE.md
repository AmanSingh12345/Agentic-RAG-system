# Components and RAG mechanisms (version 1.0)

## Components

| Component | Technology | Role |
|---|---|---|
| Web app | React, Vite, Tailwind | Login, sources, chat, reviews, usage |
| API and agent | FastAPI, LangGraph | Authentication, indexing, the question workflow |
| Relational store | PostgreSQL | Users, sources, review queue, token ledger, agent checkpoints |
| Vector store | Qdrant | Dense and sparse vectors with metadata |
| Cache | Redis | Model replies, search results, web pages |
| Model server | Ollama | qwen2.5 0.5b, 1.5b and 3b |
| Web search | SearXNG | Read-only search fallback |
| Embeddings and ranking | fastembed (bge-small-en-v1.5, BM25, MiniLM cross-encoder) | Retrieval and re-ranking |
| Verification | cross-encoder/nli-deberta-v3-base | Checks each sentence against evidence |
| Privacy | Presidio, secret patterns | Masks personal data and secrets |

## Indexing

```mermaid
flowchart LR
    A[Admin approves a source] --> B[Read-only snapshot at a fixed commit]
    B --> C[Redact secrets, mask personal data]
    C --> D[Chunk by content type]
    D --> E[Embed in batches]
    E --> F[(Qdrant)]
```

## Answering

```mermaid
flowchart TD
    Q[Question] --> G{Guardrails: on topic and safe?}
    G -- No --> X[Refusal]
    G -- Yes --> R[Hybrid search and re-rank]
    R --> E{Evidence good enough?}
    E -- Yes --> W[Write answer with citations]
    E -- No --> P[Ask the user to approve a web search]
    P --> S[Search and read pages]
    S --> W
    W --> V[Verify each sentence]
    V -- Low confidence --> H[Human review]
    V -- OK --> Z[Answer]
    H --> Z
```

If an answer says the sources do not contain it, the web is offered once. Weak web results trigger one query rewrite.

## RAG mechanisms used

| Mechanism | How it is applied | Where |
|---|---|---|
| Agentic workflow | A graph of steps with branches, retries and pauses | `agent/graph.py` |
| Dynamic chunking | Code by function or class, Markdown by heading, Kubernetes YAML by resource | `rag_pipeline/parsing/` |
| Hierarchical size control | Large sections split by paragraph, line, sentence; small fragments merged | `rag_pipeline/chunking/sizing.py` |
| Contextual headers | Repository, path and symbol are embedded with each chunk | `rag_pipeline/chunking/types.py` |
| Hybrid search | Dense plus BM25, fused with Reciprocal Rank Fusion | `rag_pipeline/retrieval/hybrid.py` |
| Metadata filtering | Source and role filters applied inside the search | `rag_pipeline/retrieval/filters.py` |
| Re-ranking | Cross-encoder keeps the best 3 | `rag_pipeline/retrieval/rerank.py` |
| Corrective RAG | Grade, refine, fall back to the web, rewrite | `rag_pipeline/corrective/` |
| Web reading | Result pages read in parallel; internal addresses refused | `websearch/fetch.py` |
| Groundedness and confidence | Sentence-level entailment against short passages | `scoring/` |
| Human in the loop | Approval before web search and before using new sources; review of weak answers | `hitl/`, `agent/nodes/` |
| Guardrails | Topic filter, injection check, secret and personal-data masking | `guardrails/`, `privacy/` |
| Cost-aware routing and judge | Small model for small tasks, larger for answers; a model judges complexity and topic | `model_router/` |
| Token budgets | Daily and monthly limits per user | `token_usage/` |

Paths are under `backend/app/`.

## Performance techniques

| Technique | Applied to |
|---|---|
| Connection pooling | PostgreSQL, and HTTP calls to Ollama and SearXNG |
| Caching | Model replies, query embeddings, search results, web pages |
| Batching | Embeddings, index writes, answer verification |
| Asynchronous and parallel work | Indexing runs off the request loop; web pages are read in parallel |
| Streaming | Progress messages. Answer text is not streamed, so checks run before it is shown |

## Access and safety

| Role | Can do |
|---|---|
| user | Ask questions, add a source (pending approval) |
| reviewer | The above, plus decide held answers |
| admin | The above, plus approve and delete sources, see usage totals |

The system never writes to, changes or runs anything in an external source. Deleting a source removes only this
system's own copy. Fetched text is treated as data, never as instructions.
