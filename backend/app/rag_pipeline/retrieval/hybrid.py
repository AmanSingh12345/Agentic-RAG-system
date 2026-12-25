from dataclasses import dataclass

from qdrant_client import models

from app.rag_pipeline.embedding.embedder import embed_query
from app.rag_pipeline.indexing.qdrant_store import (
    COLLECTION_NAME,
    DENSE_VECTOR_NAME,
    SPARSE_VECTOR_NAME,
    get_client,
)

DENSE_TOP_K = 40
SPARSE_TOP_K = 40
FUSED_TOP_K = 30


@dataclass
class RetrievedChunk:
    id: str
    score: float
    payload: dict


def hybrid_search(
    query: str, query_filter: models.Filter, limit: int = FUSED_TOP_K
) -> list[RetrievedChunk]:
    """Dense + sparse search in parallel (one round-trip), fused server-side
    with Reciprocal Rank Fusion - §7's "dense search top 40 + sparse search
    top 40 -> Reciprocal Rank Fusion -> top 30", using Qdrant's native Query
    API rather than fusing in Python."""
    embedded = embed_query(query)

    result = get_client().query_points(
        collection_name=COLLECTION_NAME,
        prefetch=[
            models.Prefetch(
                query=embedded.dense,
                using=DENSE_VECTOR_NAME,
                filter=query_filter,
                limit=DENSE_TOP_K,
            ),
            models.Prefetch(
                query=models.SparseVector(
                    indices=embedded.sparse_indices, values=embedded.sparse_values
                ),
                using=SPARSE_VECTOR_NAME,
                filter=query_filter,
                limit=SPARSE_TOP_K,
            ),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=limit,
        with_payload=True,
    )

    return [
        RetrievedChunk(id=str(point.id), score=point.score, payload=point.payload or {})
        for point in result.points
    ]
