import logging

from app.rag_pipeline.chunking.dispatcher import chunk_file
from app.rag_pipeline.connectors.github import fetch_repo_snapshot
from app.rag_pipeline.indexing.qdrant_store import delete_source, index_chunks
from app.rag_pipeline.retrieval.context import assemble_context
from app.rag_pipeline.retrieval.filters import build_filter
from app.rag_pipeline.retrieval.hybrid import hybrid_search
from app.rag_pipeline.retrieval.rerank import rerank

logger = logging.getLogger(__name__)

INDEX_BATCH_SIZE = 64


def ingest_github_repo(
    *,
    source_id: str,
    owner: str,
    repo: str,
    ref: str,
    allowed_roles: list[str],
    github_token: str | None = None,
    on_progress=None,
) -> dict:
    """Fetch -> chunk (incl. secret scan + PII mask, per §6.1/§19) -> embed
    -> index. Runs synchronously; see workers/ for where this gets called
    from (a real queue-backed worker is a later hardening step, not built
    yet - see AGENTIC_RAG_DESIGN.md §16 Phase 6)."""
    snapshot = fetch_repo_snapshot(owner, repo, ref=ref, github_token=github_token)
    repo_label = f"{owner}/{repo}"

    delete_source(source_id)  # re-indexing replaces this system's own old entries

    total_chunks = 0
    files_indexed = 0
    pending: list = []

    def flush() -> None:
        index_chunks(source_id=source_id, repo=repo_label, commit_sha=snapshot.commit_sha,
                     chunks=pending, allowed_roles=allowed_roles)
        pending.clear()
        if on_progress:
            on_progress(files_indexed, total_chunks)

    for file in snapshot.files:
        chunks = chunk_file(file.path, file.content, repo_label)
        if not chunks:
            continue
        pending.extend(chunks)
        total_chunks += len(chunks)
        files_indexed += 1
        if len(pending) >= INDEX_BATCH_SIZE:
            flush()
    if pending:
        flush()

    logger.info(
        "ingested source=%s repo=%s commit=%s files=%d chunks=%d",
        source_id, repo_label, snapshot.commit_sha, files_indexed, total_chunks,
    )
    return {
        "commit_sha": snapshot.commit_sha,
        "files_indexed": files_indexed,
        "files_total": len(snapshot.files),
        "chunks_indexed": total_chunks,
    }


def remove_source(source_id: str) -> None:
    delete_source(source_id)


def retrieve(
    query: str,
    source_ids: list[str],
    allowed_roles: list[str],
    language: str | None = None,
    path_prefix: str | None = None,
) -> list[dict]:
    """§7's retrieval pipeline: metadata filter -> hybrid search -> rerank ->
    fit context budget. Returns plain dicts (citation-ready payload fields),
    not RetrievedChunk objects, since this is the boundary the agent (Phase 3)
    will call across."""
    query_filter = build_filter(source_ids, allowed_roles, language, path_prefix)
    fused = hybrid_search(query, query_filter)
    top = rerank(query, fused)
    context = assemble_context(top)
    return [{"id": c.id, "score": c.score, **c.payload} for c in context]
