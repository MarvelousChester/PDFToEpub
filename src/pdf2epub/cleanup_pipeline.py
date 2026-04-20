from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from pdf2epub.epub_builder import build_epub_from_document
from pdf2epub.markdown_cleanup import clean_markdown_document, render_clean_markdown
from pdf2epub.models import StructuredBookDocument


@dataclass(slots=True)
class CleanBookArtifacts:
    document: StructuredBookDocument
    clean_markdown: str
    epub_bytes: bytes


def build_clean_book_artifacts(
    markdown_text: str,
    *,
    manifest_data: dict[str, Any] | None = None,
    overrides: dict[str, str | None] | None = None,
    source_name: str = "",
    identifier: str | None = None,
) -> CleanBookArtifacts:
    document = clean_markdown_document(
        markdown_text,
        manifest_data=manifest_data,
        overrides=overrides,
        source_name=source_name,
    )
    clean_markdown = render_clean_markdown(document)
    epub_bytes = build_epub_from_document(document, identifier or str(uuid4()))
    return CleanBookArtifacts(
        document=document,
        clean_markdown=clean_markdown,
        epub_bytes=epub_bytes,
    )


def cleanup_summary(document: StructuredBookDocument) -> dict[str, Any]:
    dropped_page_count = sum(1 for entry in document.page_map if entry.dropped)
    return {
        "frontmatter_count": len(document.frontmatter),
        "body_section_count": len(document.body_sections),
        "backmatter_count": len(document.backmatter),
        "page_map_count": len(document.page_map),
        "dropped_page_count": dropped_page_count,
    }
