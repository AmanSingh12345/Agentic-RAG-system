from dataclasses import dataclass
from functools import lru_cache

from fastembed import SparseTextEmbedding, TextEmbedding
from fastembed.sparse.sparse_embedding_base import SparseEmbedding

# "Light profile" from AGENTIC_RAG_DESIGN.md §3: bge-small (384-d) + BM25
# sparse, chosen for laptop-friendly CPU inference over the full bge-m3
# profile. Swapping to BAAI/bge-m3 later requires a full re-index (§3) -
# these two names are the only places that would need to change.
DENSE_MODEL = "BAAI/bge-small-en-v1.5"
SPARSE_MODEL = "Qdrant/bm25"
DENSE_DIM = 384


@dataclass
class EmbeddedText:
    dense: list[float]
    sparse_indices: list[int]
    sparse_values: list[float]


@lru_cache
def _dense_model() -> TextEmbedding:
    return TextEmbedding(model_name=DENSE_MODEL)


@lru_cache
def _sparse_model() -> SparseTextEmbedding:
    return SparseTextEmbedding(model_name=SPARSE_MODEL)


def embed_batch(texts: list[str]) -> list[EmbeddedText]:
    """Batches dense + sparse embedding together - the two passes are
    independent so this could run concurrently, but fastembed's ONNX
    sessions are CPU-bound and already parallelize internally."""
    if not texts:
        return []

    dense_vectors = list(_dense_model().embed(texts, batch_size=32))
    sparse_vectors: list[SparseEmbedding] = list(_sparse_model().embed(texts))

    return [
        EmbeddedText(
            dense=dense.tolist(),
            sparse_indices=sparse.indices.tolist(),
            sparse_values=sparse.values.tolist(),
        )
        for dense, sparse in zip(dense_vectors, sparse_vectors)
    ]


@lru_cache(maxsize=512)
def embed_query(text: str) -> EmbeddedText:
    """Queries are embedded differently from passages; repeats are cached."""
    dense = next(iter(_dense_model().query_embed(text)))
    sparse = next(iter(_sparse_model().query_embed(text)))
    return EmbeddedText(dense=dense.tolist(), sparse_indices=sparse.indices.tolist(), sparse_values=sparse.values.tolist())
