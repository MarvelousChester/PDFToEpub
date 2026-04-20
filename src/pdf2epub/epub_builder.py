from __future__ import annotations

import re
import tempfile
from pathlib import Path

import markdown
from ebooklib import epub

from pdf2epub.models import DocumentSection, StructuredBookDocument

HEADING_RE = re.compile(r"^(# .+)$", re.MULTILINE)
NUMBERED_TOC_TITLE_RE = re.compile(r"^\d+\.\s+.+$")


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


def _default_stylesheet() -> epub.EpubItem:
    return epub.EpubItem(
        uid="style",
        file_name="style/book.css",
        media_type="text/css",
        content="""
body { font-family: Georgia, serif; line-height: 1.55; margin: 5%; }
h1, h2, h3 { font-family: "Helvetica Neue", Arial, sans-serif; line-height: 1.2; }
h1 { font-size: 1.6em; margin: 0 0 0.8em; }
h2 { font-size: 1.25em; margin: 0 0 0.8em; }
h3 { font-size: 1.05em; margin: 0 0 0.8em; }
p { margin: 0 0 0.9em; text-indent: 0; }
blockquote { margin: 1em 1.2em; font-style: italic; }
pre, code { white-space: pre-wrap; }
table { border-collapse: collapse; width: 100%; margin: 1rem 0; }
th, td { border: 1px solid #ccc; padding: 0.4rem; vertical-align: top; }
img { max-width: 100%; height: auto; }
.frontmatter-section h1,
.frontmatter-section h2,
.frontmatter-section h3 { text-align: center; }
.contents-section p,
.contents-section li { font-size: 0.96em; }
.part-section h1 { letter-spacing: 0.04em; text-transform: uppercase; }
.section-section h2 { text-transform: uppercase; }
.selection-section h3 { font-style: italic; }
.backmatter-section h1,
.backmatter-section h2,
.backmatter-section h3 { margin-top: 2em; }
""".strip(),
    )


def _render_section_html(section: DocumentSection) -> str:
    body_html = markdown.markdown(
        section.markdown,
        extensions=["extra", "tables", "fenced_code", "sane_lists"],
        output_format="xhtml",
    )
    heading_level = min(max(int(section.level), 1), 6)
    title_html = f"<h{heading_level}>{section.title}</h{heading_level}>"
    return (
        "<html><head><link rel='stylesheet' href='../style/book.css'/></head>"
        f"<body><section class='{section.css_class}'>{title_html}{body_html}</section></body></html>"
    )


def _build_book_base(title: str, author: str | None, identifier: str) -> epub.EpubBook:
    book = epub.EpubBook()
    book.set_identifier(identifier)
    book.set_title(title)
    book.set_language("en")
    if author:
        book.add_author(author)
    book.add_item(_default_stylesheet())
    return book


def _toc_sections(sections: list[DocumentSection]) -> list[DocumentSection]:
    return [section for section in sections if _should_include_in_toc(section)]


def _should_include_in_toc(section: DocumentSection) -> bool:
    title = section.title.strip()
    lowered = title.lower()
    if not title or lowered in {"copyright", "contents", "back matter", "title page"}:
        return False

    if section.kind == "frontmatter":
        return lowered in {"preface", "introduction"}

    if section.kind == "backmatter":
        return lowered not in {"back matter"}

    if section.level == 1:
        return _looks_like_navigable_part_title(section)

    if section.level == 2:
        return True

    if section.level == 3:
        return _looks_like_navigable_selection_title(title)

    return False


def _looks_like_navigable_part_title(section: DocumentSection) -> bool:
    title = section.title.strip()
    lowered = title.lower()
    if not lowered.startswith("part "):
        return False
    if re.fullmatch(r"part\s+[ivxlc\d]+", lowered):
        return False
    if section.source_pages and min(section.source_pages) <= 20 and not lowered.startswith("part one"):
        return False
    return True


def _looks_like_navigable_selection_title(title: str) -> bool:
    if not NUMBERED_TOC_TITLE_RE.match(title):
        return False
    if len(title) > 70:
        return False
    if len(title.split()) > 10:
        return False
    return True


def build_epub_bytes(markdown_text: str, title: str, author: str | None, identifier: str) -> bytes:
    book = _build_book_base(title, author, identifier)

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


def build_epub_from_document(document: StructuredBookDocument, identifier: str) -> bytes:
    metadata = document.metadata
    identifier_value = metadata.isbn or identifier
    book = _build_book_base(metadata.title, metadata.author, identifier_value)
    book.set_language(metadata.language or "en")

    if metadata.editor:
        book.add_author(metadata.editor, role="edt", uid="editor")
    if metadata.publisher:
        book.add_metadata("DC", "publisher", metadata.publisher)
    if metadata.rights:
        book.add_metadata("DC", "rights", metadata.rights)
    if metadata.pubdate:
        book.add_metadata("DC", "date", metadata.pubdate)
    if metadata.isbn:
        book.add_metadata("DC", "identifier", metadata.isbn)

    chapters: list[epub.EpubHtml] = []
    toc: list[epub.EpubHtml] = []
    sections = [*document.frontmatter, *document.body_sections, *document.backmatter]
    toc_sections = set(id(section) for section in _toc_sections(sections))

    for index, section in enumerate(sections, start=1):
        chapter = epub.EpubHtml(
            title=section.title,
            file_name=f"text/{index:03d}-{_slugify(section.title)}.xhtml",
            lang=metadata.language or "en",
        )
        chapter.content = _render_section_html(section)
        book.add_item(chapter)
        chapters.append(chapter)
        if id(section) in toc_sections:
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

