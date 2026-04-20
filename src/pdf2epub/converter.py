from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Callable

from pdf2epub.cleanup_pipeline import build_clean_book_artifacts, cleanup_summary
from pdf2epub.markdown_normalizer import normalize_ocr_to_markdown
from pdf2epub.ocr_client import OcrClient
from pdf2epub.models import ConversionManifest
from pdf2epub.pdf_chunks import split_pdf_bytes
from pdf2epub.settings import Settings


INVALID_FILENAME_CHARS_RE = re.compile(r'[<>:"/\\|?*]+')


class LocalConverter:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._ocr = OcrClient(settings)

    def convert_pdf(
        self,
        *,
        pdf_path: Path,
        out: Path | None,
        title: str | None,
        author: str | None,
        editor: str | None = None,
        publisher: str | None = None,
        language: str | None = None,
        rights: str | None = None,
        pubdate: str | None = None,
        isbn: str | None = None,
        chunk_pages: int | None = None,
        max_chunk_bytes: int | None = None,
        save_markdown: bool = True,
        save_raw_markdown: bool = False,
        save_manifest: bool = True,
        progress_callback: Callable[[str], None] | None = None,
    ) -> ConversionManifest:
        source_bytes = pdf_path.read_bytes()
        if not source_bytes:
            raise ValueError("input pdf is empty")
        if self._settings.max_pdf_bytes > 0 and len(source_bytes) > self._settings.max_pdf_bytes:
            raise ValueError(f"pdf exceeds configured max size of {self._settings.max_pdf_bytes} bytes")

        effective_chunk_pages = chunk_pages or self._settings.ocr_max_chunk_pages
        effective_max_chunk_bytes = max_chunk_bytes or self._settings.ocr_max_chunk_bytes
        book_title = title or self._default_title(pdf_path.name)
        output_epub_path = self._resolve_output_path(out, book_title)
        output_epub_path.parent.mkdir(parents=True, exist_ok=True)
        output_stem = output_epub_path.with_suffix("")
        clean_markdown_path = output_stem.with_suffix(".md")
        raw_markdown_path = output_stem.with_name(f"{output_stem.name}.raw.md")
        manifest_path = output_stem.with_suffix(".json")

        chunk_list, total_pages = split_pdf_bytes(
            source_bytes,
            max_pages=effective_chunk_pages,
            max_bytes=effective_max_chunk_bytes,
        )

        combined_markdown_parts: list[str] = []
        chunk_summaries: list[dict[str, int | float | None]] = []
        weighted_confidence_total = 0.0
        confidence_page_total = 0

        if progress_callback is not None:
            progress_callback(f"Split PDF into {len(chunk_list)} chunk(s) across {total_pages} page(s).")

        for chunk in chunk_list:
            if progress_callback is not None:
                progress_callback(
                    f"OCR chunk {chunk.index + 1}/{len(chunk_list)}: pages {chunk.start_page}-{chunk.end_page}."
                )
            chunk_filename = f"{pdf_path.stem}-pages-{chunk.start_page:04d}-{chunk.end_page:04d}.pdf"
            ocr_payload = self._ocr.process_pdf(chunk_filename, chunk.content)
            self._offset_page_indexes(ocr_payload, page_number_offset=chunk.start_page - 1)
            markdown_text, metadata = normalize_ocr_to_markdown(ocr_payload)
            combined_markdown_parts.append(markdown_text.strip())

            page_count = int(metadata.get("page_count") or chunk.page_count)
            confidence = metadata.get("average_page_confidence_score")
            if isinstance(confidence, (int, float)):
                weighted_confidence_total += float(confidence) * page_count
                confidence_page_total += page_count

            chunk_summaries.append(
                {
                    "chunk_index": chunk.index + 1,
                    "start_page": chunk.start_page,
                    "end_page": chunk.end_page,
                    "page_count": page_count,
                    "average_page_confidence_score": float(confidence) if isinstance(confidence, (int, float)) else None,
                    "chunk_bytes": len(chunk.content),
                }
            )

        raw_markdown = "\n\n<!-- pagebreak -->\n\n".join(part for part in combined_markdown_parts if part).strip() + "\n"

        if progress_callback is not None:
            progress_callback("Cleaning OCR markdown into structured book sections.")

        manifest_data = {"source_pdf": str(pdf_path.resolve())}
        if title is not None:
            manifest_data["title"] = title
        if author is not None:
            manifest_data["author"] = author

        clean_artifacts = build_clean_book_artifacts(
            raw_markdown,
            manifest_data=manifest_data,
            overrides={
                "title": title,
                "author": author,
                "editor": editor,
                "publisher": publisher,
                "language": language,
                "rights": rights,
                "pubdate": pubdate,
                "isbn": isbn,
            },
            source_name=pdf_path.name,
        )
        output_epub_path.write_bytes(clean_artifacts.epub_bytes)

        if save_markdown:
            clean_markdown_path.write_text(clean_artifacts.clean_markdown, encoding="utf-8")
        if save_raw_markdown:
            raw_markdown_path.write_text(raw_markdown, encoding="utf-8")

        cleanup_metadata = cleanup_summary(clean_artifacts.document)
        resolved_metadata = clean_artifacts.document.metadata

        manifest = ConversionManifest(
            source_pdf=str(pdf_path.resolve()),
            title=resolved_metadata.title,
            author=resolved_metadata.author,
            page_count=total_pages,
            chunk_count=len(chunk_list),
            clean_markdown_path=str(clean_markdown_path.resolve()) if save_markdown else "",
            raw_markdown_path=str(raw_markdown_path.resolve()) if save_raw_markdown else "",
            epub_path=str(output_epub_path.resolve()),
            manifest_path=str(manifest_path.resolve()) if save_manifest else "",
            ocr_model=self._settings.ocr_model,
            vertex_ai_region=self._settings.vertex_ai_region,
            average_page_confidence_score=round(weighted_confidence_total / confidence_page_total, 4)
            if confidence_page_total
            else None,
            cleanup_warnings=list(clean_artifacts.document.warnings),
            cleanup_page_map=list(clean_artifacts.document.page_map),
            metadata={
                "chunk_pages": effective_chunk_pages,
                "max_chunk_bytes": effective_max_chunk_bytes,
                "ocr_backend": "ollama",
                "ollama_base_url": self._settings.ollama_base_url,
                "ocr_prompt": self._settings.ocr_prompt,
                "chunks": chunk_summaries,
                "book_metadata": resolved_metadata.model_dump(mode="json"),
                "cleanup_summary": cleanup_metadata,
            },
        )

        if save_manifest:
            manifest.metadata["manifest_path"] = str(manifest_path.resolve())
            manifest_path.write_text(
                json.dumps(manifest.model_dump(mode="json"), indent=2, sort_keys=True),
                encoding="utf-8",
            )

        if progress_callback is not None:
            progress_callback(f"Wrote cleaned EPUB to {output_epub_path.resolve()}.")

        return manifest

    @staticmethod
    def _default_title(filename: str) -> str:
        return Path(filename).stem.replace("_", " ").replace("-", " ").strip() or "Untitled"

    @staticmethod
    def _safe_stem(value: str) -> str:
        cleaned = INVALID_FILENAME_CHARS_RE.sub("-", value).strip().rstrip(".")
        return cleaned or "book"

    def _resolve_output_path(self, out: Path | None, title: str) -> Path:
        safe_name = self._safe_stem(title)
        if out is None:
            return Path.cwd() / f"{safe_name}.epub"
        if out.exists() and out.is_dir():
            return out / f"{safe_name}.epub"
        if out.suffix.lower() == ".epub":
            return out
        return out / f"{safe_name}.epub"

    @staticmethod
    def _offset_page_indexes(ocr_payload: dict, *, page_number_offset: int) -> None:
        pages = ocr_payload.get("pages")
        if not isinstance(pages, list):
            return
        for index, page in enumerate(pages):
            if isinstance(page, dict):
                current_index = page.get("index")
                if isinstance(current_index, int):
                    page["index"] = current_index + page_number_offset
                else:
                    page["index"] = index + page_number_offset
