from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.db.models import Role, SourceStatus


class CreateSourceRequest(BaseModel):
    owner: str = Field(min_length=1, max_length=255)
    repo: str = Field(min_length=1, max_length=255)
    ref: str = Field(default="HEAD", max_length=255)
    allowed_roles: list[Role] = Field(default_factory=lambda: [Role.USER])


class SourceResponse(BaseModel):
    id: UUID
    owner: str
    repo: str
    ref: str
    commit_sha: str | None
    status: SourceStatus
    allowed_roles: list[str]
    error_message: str | None
    files_indexed: int
    chunks_indexed: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
