from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ConversionManifest(BaseModel):
    source_pdf: str
    title: str
    author: str | None = None
    page_count: int
    chunk_count: int
    markdown_path: str
    epub_path: str
    manifest_path: str
    ocr_model: str
    vertex_ai_region: str
    average_page_confidence_score: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

