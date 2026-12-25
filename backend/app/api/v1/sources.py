import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user, require_role
from app.db.models import Role, Source, SourceStatus, User
from app.db.session import get_db
from app.rag_pipeline.pipeline import remove_source
from app.schemas.sources import CreateSourceRequest, SourceResponse
from app.workers.ingestion import run_ingestion

router = APIRouter(prefix="/sources", tags=["sources"])


@router.post("", response_model=SourceResponse, status_code=status.HTTP_201_CREATED)
async def create_source(
    body: CreateSourceRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Source:
    """Always created as pending - §11's mandatory "admin approves" gate
    means no fetch happens until POST /sources/{id}/approve."""
    source = Source(
        owner=body.owner,
        repo=body.repo,
        ref=body.ref,
        allowed_roles=[r.value for r in body.allowed_roles],
        status=SourceStatus.PENDING,
        created_by=user.id,
    )
    db.add(source)
    await db.commit()
    await db.refresh(source)
    return source


@router.get("", response_model=list[SourceResponse])
async def list_sources(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Source]:
    result = await db.scalars(select(Source).order_by(Source.created_at.desc()))
    return list(result.all())


@router.get("/{source_id}", response_model=SourceResponse)
async def get_source(
    source_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Source:
    source = await db.get(Source, source_id)
    if source is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Source not found")
    return source


@router.post("/{source_id}/approve", response_model=SourceResponse)
async def approve_source(
    source_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    admin: User = Depends(require_role(Role.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> Source:
    source = await db.get(Source, source_id)
    if source is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Source not found")
    if source.status != SourceStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=f"Source is {source.status.value}, not pending")

    source.status = SourceStatus.PROCESSING
    await db.commit()
    await db.refresh(source)

    background_tasks.add_task(run_ingestion, source.id)
    return source


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source_endpoint(
    source_id: uuid.UUID,
    admin: User = Depends(require_role(Role.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Removes only this system's own copy and index entries (§20) - never
    touches the source repository on GitHub."""
    source = await db.get(Source, source_id)
    if source is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Source not found")

    remove_source(str(source.id))
    await db.delete(source)
    await db.commit()
