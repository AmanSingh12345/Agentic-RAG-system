import asyncio
import logging
import uuid

from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import Source, SourceStatus
from app.db.pool import get_pool
from app.db.session import AsyncSessionLocal
from app.rag_pipeline.pipeline import ingest_github_repo

logger = logging.getLogger(__name__)


def _save_progress(source_id: uuid.UUID, files: int, chunks: int) -> None:
    with get_pool().connection() as conn:
        conn.execute("UPDATE sources SET files_indexed = %s, chunks_indexed = %s WHERE id = %s",
                     (files, chunks, source_id))


async def run_ingestion(source_id: uuid.UUID) -> None:
    """Runs after a request returns (triggered via FastAPI BackgroundTasks
    from the approve endpoint), with its own DB session since the request's
    session is already closed by then. A real queue-backed worker (Redis/RQ,
    matching the `workers/` folder's intent) is later hardening, not built
    yet - this keeps ingestion out of the request/response cycle in the
    meantime, which is the part that actually matters for not blocking the
    HTTP call on a potentially slow repo fetch + embed + index."""
    async with AsyncSessionLocal() as db:
        source = await db.scalar(select(Source).where(Source.id == source_id))
        if source is None:
            logger.error("run_ingestion: source %s not found", source_id)
            return

        settings = get_settings()
        try:
            # In a worker thread, so the site keeps responding while indexing.
            result = await asyncio.to_thread(
                ingest_github_repo,
                source_id=str(source.id),
                owner=source.owner,
                repo=source.repo,
                ref=source.ref,
                allowed_roles=list(source.allowed_roles),
                github_token=settings.github_token or None,
                on_progress=lambda files, chunks: _save_progress(source.id, files, chunks),
            )
            source.commit_sha = result["commit_sha"]
            source.files_indexed = result["files_indexed"]
            source.chunks_indexed = result["chunks_indexed"]
            source.status = SourceStatus.READY
        except Exception as exc:  # noqa: BLE001 - must always record status, whatever failed
            logger.exception("ingestion failed for source %s", source_id)
            source.status = SourceStatus.FAILED
            source.error_message = str(exc)[:2000]

        await db.commit()
