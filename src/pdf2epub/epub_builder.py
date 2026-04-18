from __future__ import annotations

import re
import tempfile
from pathlib import Path

import markdown
from ebooklib import epub


HEADING_RE = re.compile(r"^(# .+)$", re.MULTILINE)


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned or "chapter"


def _split_sections(markdown_text: str) -> list[tuple[str, str]]:
    matches = list(HEADING_RE.finditer(markdown_text))
    if not matches:
        chunks = [chunk.strip() for chunk in markdown_text.split("<!-- pagebreak -->") if chunk.strip()]
        return [(f"Section {index + 1}", chunk) for index, chunk in enumerate(chunks)] or [("Section 1", markdown_text)]

    sections: list[tuple[str, str]] = []
    for index, match in enumerate(matches):
        title = match.group(1).lstrip("# ").strip()
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(markdown_text)
        sections.append((title, markdown_text[start:end].strip()))
    return sections


def build_epub_bytes(markdown_text: str, title: str, author: str | None, identifier: str) -> bytes:
    book = epub.EpubBook()
    book.set_identifier(identifier)
    book.set_title(title)
    book.set_language("en")
    if author:
        book.add_author(author)

    stylesheet = epub.EpubItem(
        uid="style",
        file_name="style/book.css",
        media_type="text/css",
        content="""
body { font-family: Georgia, serif; line-height: 1.5; }
h1, h2, h3 { font-family: "Helvetica Neue", Arial, sans-serif; }
pre, code { white-space: pre-wrap; }
table { border-collapse: collapse; width: 100%; margin: 1rem 0; }
th, td { border: 1px solid #ccc; padding: 0.4rem; vertical-align: top; }
img { max-width: 100%; height: auto; }
""".strip(),
    )
    book.add_item(stylesheet)

    chapters: list[epub.EpubHtml] = []
    toc: list[epub.EpubHtml] = []

    for index, (chapter_title, chapter_markdown) in enumerate(_split_sections(markdown_text), start=1):
        html = markdown.markdown(
            chapter_markdown,
            extensions=["extra", "tables", "fenced_code", "sane_lists"],
            output_format="xhtml",
        )
        chapter = epub.EpubHtml(
            title=chapter_title,
            file_name=f"text/{index:03d}-{_slugify(chapter_title)}.xhtml",
            lang="en",
        )
        chapter.content = f"<html><head><link rel='stylesheet' href='../style/book.css'/></head><body>{html}</body></html>"
        book.add_item(chapter)
        chapters.append(chapter)
        toc.append(chapter)

    book.toc = tuple(toc)
    book.spine = ["nav", *chapters]
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())

    with tempfile.NamedTemporaryFile(suffix=".epub", delete=False) as handle:
        temp_path = Path(handle.name)

    try:
        epub.write_epub(str(temp_path), book)
        return temp_path.read_bytes()
    finally:
        temp_path.unlink(missing_ok=True)

