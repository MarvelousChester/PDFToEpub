from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class BookMetadata(BaseModel):
    title: str
    author: str | None = None
    editor: str | None = None
    publisher: str | None = None
    language: str = "en"
    rights: str | None = None
    pubdate: str | None = None
    isbn: str | None = None


class DocumentSection(BaseModel):
    title: str
    level: int = 1
    kind: str = "body"
    markdown: str = ""
    source_pages: list[int] = Field(default_factory=list)
    css_class: str = "body-section"


class PageMapEntry(BaseModel):
    source_page: int | None = None
    classification: str
    section_title: str | None = None
    dropped: bool = False
    warnings: list[str] = Field(default_factory=list)


class StructuredBookDocument(BaseModel):
    metadata: BookMetadata
    frontmatter: list[DocumentSection] = Field(default_factory=list)
    body_sections: list[DocumentSection] = Field(default_factory=list)
    backmatter: list[DocumentSection] = Field(default_factory=list)
    page_map: list[PageMapEntry] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ConversionManifest(BaseModel):
    source_pdf: str
    title: str
    author: str | None = None
    page_count: int
    chunk_count: int
    clean_markdown_path: str
    raw_markdown_path: str = ""
    epub_path: str
    manifest_path: str
    ocr_model: str
    vertex_ai_region: str
    average_page_confidence_score: float | None = None
    cleanup_warnings: list[str] = Field(default_factory=list)
    cleanup_page_map: list[PageMapEntry] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

