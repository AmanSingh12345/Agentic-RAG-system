from functools import lru_cache

from fastembed.rerank.cross_encoder import TextCrossEncoder

from app.rag_pipeline.retrieval.hybrid import RetrievedChunk

# "Light profile" choice (see embedder.py) over the full BAAI/bge-reranker-v2-m3.
RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"
RERANK_TOP_K = 3


@lru_cache
def _reranker() -> TextCrossEncoder:
    return TextCrossEncoder(model_name=RERANK_MODEL)


def score_texts(query: str, texts: list[str]) -> list[float]:
    """Exposed for corrective/refiner.py, which scores strips of a chunk
    against the query - reuses the same loaded model rather than spinning up
    a second cross-encoder instance."""
    if not texts:
        return []
    return [float(s) for s in _reranker().rerank(query, texts)]


def rerank(query: str, chunks: list[RetrievedChunk], top_k: int = RERANK_TOP_K) -> list[RetrievedChunk]:
    """Cross-encoder rerank, usually the slowest retrieval step on CPU (§7) -
    callers should lower FUSED_TOP_K first if latency is the bottleneck,
    rather than skipping this step, since it is where most precision comes
    from."""
    if not chunks:
        return []

    documents = [c.payload.get("text", "") for c in chunks]
    scores = list(_reranker().rerank(query, documents))

    reranked = sorted(zip(chunks, scores), key=lambda pair: pair[1], reverse=True)
    return [
        RetrievedChunk(id=c.id, score=float(score), payload=c.payload)
        for c, score in reranked[:top_k]
    ]
