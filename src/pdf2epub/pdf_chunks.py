from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader, PdfWriter


@dataclass(frozen=True)
class PdfChunk:
    index: int
    start_page: int
    end_page: int
    content: bytes

    @property
    def page_count(self) -> int:
        return self.end_page - self.start_page + 1


def split_pdf_bytes(content: bytes, *, max_pages: int, max_bytes: int) -> tuple[list[PdfChunk], int]:
    reader = PdfReader(BytesIO(content))
    total_pages = len(reader.pages)
    if total_pages == 0:
        raise ValueError("pdf has no pages")

    chunks: list[PdfChunk] = []
    start_page = 0
    chunk_index = 0

    while start_page < total_pages:
        end_page = min(start_page + max_pages, total_pages)
        chunk_bytes = _build_chunk_bytes(reader, start_page, end_page)

        while len(chunk_bytes) > max_bytes and end_page - start_page > 1:
            end_page -= 1
            chunk_bytes = _build_chunk_bytes(reader, start_page, end_page)

        if len(chunk_bytes) > max_bytes:
            size_mb = len(chunk_bytes) / (1024 * 1024)
            raise ValueError(
                f"single page {start_page + 1} exceeds the configured chunk size limit ({size_mb:.2f} MiB)"
            )

        chunks.append(
            PdfChunk(
                index=chunk_index,
                start_page=start_page + 1,
                end_page=end_page,
                content=chunk_bytes,
            )
        )
        chunk_index += 1
        start_page = end_page

    return chunks, total_pages


def _build_chunk_bytes(reader: PdfReader, start_page: int, end_page: int) -> bytes:
    writer = PdfWriter()
    for page_index in range(start_page, end_page):
        writer.add_page(reader.pages[page_index])

    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()
