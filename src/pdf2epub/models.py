from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ArtifactKind(str, Enum):
    EPUB = "epub"
    MARKDOWN = "markdown"
    MANIFEST = "manifest"


class JobManifest(BaseModel):
    job_id: str
    status: JobStatus
    title: str
    author: str | None = None
    source_filename: str
    source_content_type: str
    source_object: str
    source_bytes: int
    markdown_object: str | None = None
    epub_object: str | None = None
    submitted_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    error: str | None = None
    mistral_model: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class CreateJobResponse(BaseModel):
    job_id: str
    status: JobStatus


class WorkerTaskPayload(BaseModel):
    job_id: str

