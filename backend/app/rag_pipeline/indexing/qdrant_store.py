import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache

from qdrant_client import QdrantClient, models

from app.core.config import get_settings
from app.rag_pipeline.chunking.types import Chunk
from app.rag_pipeline.embedding.embedder import DENSE_DIM, DENSE_MODEL, SPARSE_MODEL, embed_batch

COLLECTION_NAME = "rag_chunks"
DENSE_VECTOR_NAME = "dense"
SPARSE_VECTOR_NAME = "sparse"


@lru_cache
def get_client() -> QdrantClient:
    settings = get_settings()
    return QdrantClient(
        host=settings.qdrant_host,
        port=settings.qdrant_port,
        api_key=settings.qdrant_api_key or None,
        https=False,
    )


def ensure_collection() -> None:
    client = get_client()
    if client.collection_exists(COLLECTION_NAME):
        return

    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config={
            DENSE_VECTOR_NAME: models.VectorParams(size=DENSE_DIM, distance=models.Distance.COSINE),
        },
        sparse_vectors_config={
            SPARSE_VECTOR_NAME: models.SparseVectorParams(
                modifier=models.Modifier.IDF if SPARSE_MODEL == "Qdrant/bm25" else None,
            ),
        },
    )
    for field_name, schema in [
        ("source_id", models.PayloadSchemaType.KEYWORD),
        ("allowed_roles", models.PayloadSchemaType.KEYWORD),
        ("language", models.PayloadSchemaType.KEYWORD),
        ("path", models.PayloadSchemaType.KEYWORD),
    ]:
        client.create_payload_index(COLLECTION_NAME, field_name=field_name, field_schema=schema)


def _point_id(source_id: str, path: str, start_line: int, end_line: int, text: str) -> str:
    # The text is part of the id: several chunks can share line numbers (e.g. JSON keys).
    raw = f"{source_id}:{path}:{start_line}:{end_line}:{hashlib.sha256(text.encode('utf-8')).hexdigest()}"
    return str(uuid.uuid5(uuid.NAMESPACE_URL, raw))


@dataclass
class IndexedChunkInfo:
    point_id: str
    path: str
    start_line: int
    end_line: int


def index_chunks(
    *,
    source_id: str,
    repo: str,
    commit_sha: str,
    chunks: list[Chunk],
    allowed_roles: list[str],
) -> list[IndexedChunkInfo]:
    """Embeds and upserts chunks, per the §6.3 metadata schema. Re-running
    with the same (source_id, path, start_line, end_line) overwrites the
    same point deterministically (uuid5), so re-ingesting an unchanged file
    is a no-op at the storage level rather than creating duplicates."""
    ensure_collection()
    if not chunks:
        return []

    embeddings = embed_batch([c.embedding_text for c in chunks])
    now = datetime.now(timezone.utc).isoformat()

    points = []
    infos = []
    for chunk, emb in zip(chunks, embeddings):
        point_id = _point_id(source_id, chunk.path, chunk.start_line, chunk.end_line, chunk.text)
        content_hash = hashlib.sha256(chunk.text.encode("utf-8")).hexdigest()

        payload = {
            "source_id": source_id,
            "repo": repo,
            "commit_sha": commit_sha,
            "path": chunk.path,
            "language": chunk.language,
            "content_type": chunk.content_type,
            "symbol": chunk.symbol,
            "start_line": chunk.start_line,
            "end_line": chunk.end_line,
            "content_hash": f"sha256:{content_hash}",
            "allowed_roles": allowed_roles,
            "embed_model": DENSE_MODEL,
            "indexed_at": now,
            "text": chunk.text,
        }
        points.append(
            models.PointStruct(
                id=point_id,
                vector={
                    DENSE_VECTOR_NAME: emb.dense,
                    SPARSE_VECTOR_NAME: models.SparseVector(
                        indices=emb.sparse_indices, values=emb.sparse_values
                    ),
                },
                payload=payload,
            )
        )
        infos.append(
            IndexedChunkInfo(
                point_id=point_id, path=chunk.path, start_line=chunk.start_line, end_line=chunk.end_line
            )
        )

    get_client().upsert(collection_name=COLLECTION_NAME, points=points)
    return infos


def source_paths(source_ids: list[str]) -> list[str]:
    """Distinct file paths indexed for these sources (first 5,000 chunks)."""
    client = get_client()
    if not client.collection_exists(COLLECTION_NAME):
        return []
    points, _ = client.scroll(
        COLLECTION_NAME,
        scroll_filter=models.Filter(must=[models.FieldCondition(key="source_id", match=models.MatchAny(any=source_ids))]),
        limit=5000, with_payload=["path"], with_vectors=False,
    )
    return list({p.payload["path"] for p in points})


def delete_source(source_id: str) -> None:
    """Removes only this system's own index entries for a source - never
    touches the original repo (§20's read-only guarantee)."""
    client = get_client()
    if not client.collection_exists(COLLECTION_NAME):
        return
    client.delete(
        collection_name=COLLECTION_NAME,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[models.FieldCondition(key="source_id", match=models.MatchValue(value=source_id))]
            )
        ),
    )


def count_chunks(source_id: str) -> int:
    client = get_client()
    if not client.collection_exists(COLLECTION_NAME):
        return 0
    result = client.count(
        collection_name=COLLECTION_NAME,
        count_filter=models.Filter(
            must=[models.FieldCondition(key="source_id", match=models.MatchValue(value=source_id))]
        ),
    )
    return result.count
