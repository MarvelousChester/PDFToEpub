from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pdf2epub.models import BookMetadata, DocumentSection, PageMapEntry, StructuredBookDocument


PAGEBREAK_TOKEN = "<!-- pagebreak -->"
PAGE_HEADING_RE = re.compile(r"^\s*##\s+Page\s+(\d+)\s*$", re.IGNORECASE)
PART_RE = re.compile(r"^PART\s+([A-Z0-9IVXLC]+)(?::\s*(.+))?$", re.IGNORECASE)
SECTION_RE = re.compile(r"^SECTION\s+([A-Z0-9IVXLC]+)(?::\s*(.+))?$", re.IGNORECASE)
INTRODUCTION_RE = re.compile(r"^INTRODUCTION(?:\s+BY\s+.+)?$", re.IGNORECASE)
PREFACE_RE = re.compile(r"^PREFACE$", re.IGNORECASE)
NUMBERED_TITLE_RE = re.compile(r"^(\d+)\.\s+(.+)$")
NUMBER_ONLY_RE = re.compile(r"^(\d+)\.$")
ALL_CAPS_TOKEN_RE = re.compile(r"^[A-Z0-9 ,:;'\-\(\)\[\]\.&/]+$")
TITLEISH_RE = re.compile(r"^[A-Z][A-Za-z0-9 ,:;'\-\(\)\[\]\.&/]+$")
LISTISH_RE = re.compile(r"^(?:\d+[\.\)]|[IVXLC]+[\.\)]|[-*•])\s+")
PAGE_NUMBER_TRAIL_RE = re.compile(r"\s+\d{1,4}$")

MOJIBAKE_REPLACEMENTS = {
    "Â©": "©",
    "Â®": "®",
    "â€”": "—",
    "â€“": "–",
    "â€œ": "“",
    "â€": "”",
    "â€˜": "‘",
    "â€™": "’",
    "â€¦": "…",
    "â€": "\"",
}

OCR_APOLOGY_PHRASES = (
    "the image provided is too blurry",
    "no text can be extracted",
    "no discernible content",
    "heavily blurred",
    "low-resolution",
    "illegible document",
)

COPYRIGHT_HINTS = (
    "copyright",
    "isbn",
    "library of congress",
    "all rights reserved",
    "published in the united states",
)

BACK_MATTER_HINTS = (
    "acknowledg",
    "permissions",
    "bibliograph",
    "notes",
    "index",
    "credits",
)


@dataclass
class WorkingPage:
    index: int
    source_page: int | None
    raw_text: str
    lines: list[str] = field(default_factory=list)
    classification: str = "body"
    heading: str | None = None
    heading_lines: list[str] = field(default_factory=list)
    heading_level: int = 3
    dropped: bool = False
    warnings: list[str] = field(default_factory=list)
    cleaned_text: str = ""
    heading_kind: str | None = None


def clean_markdown_document(
    markdown_text: str,
    *,
    manifest_data: dict[str, Any] | None = None,
    overrides: dict[str, str | None] | None = None,
    source_name: str = "",
) -> StructuredBookDocument:
    pages = parse_markdown_pages(markdown_text)
    if not pages:
        metadata = resolve_book_metadata([], manifest_data=manifest_data, overrides=overrides, source_name=source_name)
        return StructuredBookDocument(metadata=metadata, warnings=["No markdown pages were found."])

    header_candidates = _repeated_edge_candidates(pages, edge="top")
    footer_candidates = _repeated_edge_candidates(pages, edge="bottom")

    for page in pages:
        page.lines = _remove_repeated_edges(page.lines, header_candidates, footer_candidates)
        _classify_page(page, total_pages=len(pages))
        _detect_heading(page)
        _finalize_page_text(page)

    metadata = resolve_book_metadata(pages, manifest_data=manifest_data, overrides=overrides, source_name=source_name)
    return assemble_book_document(pages, metadata)


def render_clean_markdown(document: StructuredBookDocument) -> str:
    chunks: list[str] = []
    for section in [*document.frontmatter, *document.body_sections, *document.backmatter]:
        heading = "#" * min(max(section.level, 1), 6)
        body = section.markdown.strip()
        block = f"{heading} {section.title}".strip()
        if body:
            block = f"{block}\n\n{body}"
        chunks.append(block.strip())
    return "\n\n".join(chunk for chunk in chunks if chunk).strip() + "\n"


def parse_markdown_pages(markdown_text: str) -> list[WorkingPage]:
    parts = [part.strip() for part in markdown_text.split(PAGEBREAK_TOKEN)]
    pages: list[WorkingPage] = []
    for index, part in enumerate(parts):
        if not part:
            continue
        source_page: int | None = None
        body_lines = [line.rstrip() for line in _normalize_text(part).splitlines()]
        while body_lines and not body_lines[0].strip():
            body_lines.pop(0)
        if body_lines:
            match = PAGE_HEADING_RE.match(body_lines[0])
            if match:
                source_page = int(match.group(1))
                body_lines = body_lines[1:]
        body_lines = [line.rstrip() for line in body_lines]
        raw_text = "\n".join(body_lines).strip()
        pages.append(
            WorkingPage(
                index=index,
                source_page=source_page,
                raw_text=raw_text,
                lines=[line for line in body_lines],
            )
        )
    return pages


def resolve_book_metadata(
    pages: list[WorkingPage],
    *,
    manifest_data: dict[str, Any] | None,
    overrides: dict[str, str | None] | None,
    source_name: str,
) -> BookMetadata:
    overrides = overrides or {}
    manifest_data = manifest_data or {}

    inferred_title = _infer_title_from_pages(pages)
    inferred_editor = _infer_editor_from_pages(pages)
    fallback_title = Path(source_name).stem.replace("_", " ").replace("-", " ").strip() or "Untitled"

    title = overrides.get("title") or manifest_data.get("title") or inferred_title or fallback_title
    author = overrides.get("author") or manifest_data.get("author")
    editor = overrides.get("editor") or manifest_data.get("editor") or inferred_editor
    publisher = overrides.get("publisher") or manifest_data.get("publisher")
    language = overrides.get("language") or manifest_data.get("language") or "en"
    rights = overrides.get("rights") or manifest_data.get("rights")
    pubdate = overrides.get("pubdate") or manifest_data.get("pubdate")
    isbn = overrides.get("isbn") or manifest_data.get("isbn")

    return BookMetadata(
        title=title,
        author=author,
        editor=editor,
        publisher=publisher,
        language=language,
        rights=rights,
        pubdate=pubdate,
        isbn=isbn,
    )


def assemble_book_document(pages: list[WorkingPage], metadata: BookMetadata) -> StructuredBookDocument:
    document = StructuredBookDocument(metadata=metadata)
    current_body: DocumentSection | None = None
    current_back: DocumentSection | None = None
    body_started = False

    for page in pages:
        page_map = PageMapEntry(
            source_page=page.source_page,
            classification=page.classification,
            dropped=page.dropped,
            warnings=list(page.warnings),
        )

        if page.dropped or not page.cleaned_text.strip():
            page_map.dropped = True
            document.page_map.append(page_map)
            continue

        if not body_started and page.classification in {"cover/title", "copyright", "contents", "front matter"}:
            if (
                document.frontmatter
                and document.frontmatter[-1].kind == "frontmatter"
                and document.frontmatter[-1].title == (page.heading or {
                    "cover/title": "Title Page",
                    "copyright": "Copyright",
                    "contents": "Contents",
                    "front matter": "Front Matter",
                }.get(page.classification, "Front Matter"))
            ):
                section = document.frontmatter[-1]
                _append_page_to_section(section, page)
            else:
                section = _frontmatter_section_for_page(page)
                document.frontmatter.append(section)
            page_map.section_title = section.title
            document.page_map.append(page_map)
            continue

        if page.classification == "back matter":
            body_started = True
            if page.heading or current_back is None:
                current_back = _new_section_from_page(page, kind="backmatter")
                document.backmatter.append(current_back)
            else:
                _append_page_to_section(current_back, page)
            page_map.section_title = current_back.title
            document.page_map.append(page_map)
            continue

        body_started = True
        current_back = None
        if page.heading or current_body is None:
            current_body = _new_section_from_page(page, kind="body")
            document.body_sections.append(current_body)
        else:
            _append_page_to_section(current_body, page)
        page_map.section_title = current_body.title
        document.page_map.append(page_map)

    document.warnings.extend(
        f"Removed source page {entry.source_page} during markdown cleanup."
        for entry in document.page_map
        if entry.dropped and entry.source_page is not None
    )
    return document


def _frontmatter_section_for_page(page: WorkingPage) -> DocumentSection:
    title = page.heading or {
        "cover/title": "Title Page",
        "copyright": "Copyright",
        "contents": "Contents",
        "front matter": "Front Matter",
    }.get(page.classification, "Front Matter")
    css_class = {
        "cover/title": "frontmatter-section titlepage-section",
        "copyright": "frontmatter-section copyright-section",
        "contents": "frontmatter-section contents-section",
        "front matter": "frontmatter-section",
    }.get(page.classification, "frontmatter-section")
    return DocumentSection(
        title=title,
        level=1,
        kind="frontmatter",
        markdown=page.cleaned_text,
        source_pages=_page_source_list(page),
        css_class=css_class,
    )


def _new_section_from_page(page: WorkingPage, *, kind: str) -> DocumentSection:
    title = page.heading or _default_section_title(page, kind)
    if kind == "backmatter":
        css_class = "backmatter-section"
        level = 1
    else:
        css_class = {
            "part": "body-section part-section",
            "section": "body-section section-section",
            "selection": "body-section selection-section",
            "introduction": "body-section section-section",
        }.get(page.heading_kind or "", "body-section")
        level = page.heading_level if page.heading else 2
    return DocumentSection(
        title=title,
        level=level,
        kind=kind,
        markdown=page.cleaned_text,
        source_pages=_page_source_list(page),
        css_class=css_class,
    )


def _append_page_to_section(section: DocumentSection, page: WorkingPage) -> None:
    addition = page.cleaned_text.strip()
    if not addition:
        return
    if section.markdown.strip():
        section.markdown = f"{section.markdown.rstrip()}\n\n{addition}"
    else:
        section.markdown = addition
    if page.source_page is not None and page.source_page not in section.source_pages:
        section.source_pages.append(page.source_page)


def _default_section_title(page: WorkingPage, kind: str) -> str:
    if kind == "backmatter":
        return "Back Matter"
    if page.classification == "part opener":
        return "Part"
    if page.classification == "section opener":
        return "Section"
    return "Body"


def _page_source_list(page: WorkingPage) -> list[int]:
    return [page.source_page] if page.source_page is not None else []


def _classify_page(page: WorkingPage, *, total_pages: int) -> None:
    text = "\n".join(line for line in page.lines if line.strip()).strip()
    lowered = text.lower()
    if not text or _is_ocr_apology(text):
        page.classification = "blank"
        page.dropped = True
        page.warnings.append("Dropped blank/OCR apology page.")
        return
    if any(hint in lowered for hint in COPYRIGHT_HINTS):
        page.classification = "copyright"
        return
    if _looks_like_contents_page(page.lines):
        page.classification = "contents"
        return
    if _find_part_heading(page.lines):
        page.classification = "part opener"
        return
    if _find_section_heading(page.lines):
        page.classification = "section opener"
        return
    if page.index <= 20 and _find_frontmatter_heading(page.lines):
        page.classification = "front matter"
        return
    if page.index >= max(total_pages - max(total_pages // 6, 20), 0) and any(hint in lowered for hint in BACK_MATTER_HINTS):
        page.classification = "back matter"
        return
    if page.index <= 5 and _looks_like_title_page(page.lines):
        page.classification = "cover/title"
        return
    page.classification = "body"


def _detect_heading(page: WorkingPage) -> None:
    if page.classification == "cover/title":
        title = _collect_cover_title(page.lines)
        if title:
            page.heading = title
            page.heading_lines = title.split(" / ")
            page.heading_level = 1
            page.heading_kind = "title"
        return
    if page.classification == "copyright":
        page.heading = "Copyright"
        page.heading_level = 1
        page.heading_kind = "copyright"
        return
    if page.classification == "contents":
        page.heading = "Contents"
        page.heading_level = 1
        page.heading_kind = "contents"
        return
    if page.classification == "front matter":
        for line in page.lines[:8]:
            stripped = line.strip()
            if not stripped:
                continue
            if PREFACE_RE.match(stripped):
                page.heading = "Preface"
                page.heading_lines = [stripped]
                page.heading_level = 1
                page.heading_kind = "frontmatter"
                return
            if INTRODUCTION_RE.match(stripped):
                page.heading = "Introduction"
                page.heading_lines = [stripped]
                page.heading_level = 1
                page.heading_kind = "frontmatter"
                return
        return

    part_heading = _find_part_heading(page.lines)
    if part_heading:
        page.heading = part_heading
        page.heading_lines = _heading_lines_for(page.lines, part_heading)
        page.heading_level = 1
        page.heading_kind = "part"
        return

    section_heading = _find_section_heading(page.lines)
    if section_heading:
        page.heading = section_heading
        page.heading_lines = _heading_lines_for(page.lines, section_heading)
        page.heading_level = 2
        page.heading_kind = "section"
        return

    numbered_heading = _find_numbered_heading(page.lines)
    if numbered_heading:
        page.heading = numbered_heading
        page.heading_lines = _heading_lines_for(page.lines, numbered_heading)
        page.heading_level = 3
        page.heading_kind = "selection"
        return

    for line in page.lines[:6]:
        stripped = line.strip()
        if INTRODUCTION_RE.match(stripped):
            page.heading = "Introduction"
            page.heading_lines = [stripped]
            page.heading_level = 2
            page.heading_kind = "introduction"
            return

    if page.classification == "back matter":
        for line in page.lines[:6]:
            stripped = line.strip()
            if _looks_like_heading_line(stripped):
                page.heading = _humanize_heading(stripped)
                page.heading_lines = [stripped]
                page.heading_level = 1
                page.heading_kind = "backmatter"
                return


def _finalize_page_text(page: WorkingPage) -> None:
    visible_lines = [line.rstrip() for line in page.lines]
    if page.heading_lines:
        visible_lines = _strip_leading_heading_lines(visible_lines, page.heading_lines)
    visible_text = _rewrap_lines(visible_lines, preserve_linebreaks=page.classification in {"cover/title", "contents"})
    source_comment = f"<!-- source_page: {page.source_page} -->"
    page.cleaned_text = source_comment if not visible_text else f"{source_comment}\n\n{visible_text}"


def _rewrap_lines(lines: list[str], *, preserve_linebreaks: bool) -> str:
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if current:
                blocks.append(current)
                current = []
            continue
        current.append(stripped)
    if current:
        blocks.append(current)

    rendered_blocks: list[str] = []
    for block in blocks:
        if preserve_linebreaks or _should_preserve_block(block):
            rendered_blocks.append("\n".join(block))
        else:
            rendered_blocks.append(_join_wrapped_lines(block))
    return "\n\n".join(block for block in rendered_blocks if block).strip()


def _join_wrapped_lines(lines: list[str]) -> str:
    if not lines:
        return ""
    text = lines[0]
    for line in lines[1:]:
        if text.endswith("-") and line and line[0].islower() and not re.search(r"[A-Z]{2,}$", text[-8:]):
            text = text[:-1] + line.lstrip()
        else:
            text = f"{text} {line.lstrip()}"
    return re.sub(r"\s{2,}", " ", text).strip()


def _should_preserve_block(block: list[str]) -> bool:
    if not block:
        return False
    if any(PART_RE.match(line) or SECTION_RE.match(line) or INTRODUCTION_RE.match(line) for line in block):
        return True
    if any(LISTISH_RE.match(line) for line in block):
        return True
    if len(block) > 1 and all(_looks_like_heading_line(line) for line in block):
        return True
    return False


def _remove_repeated_edges(
    lines: list[str],
    header_candidates: set[tuple[str, ...]],
    footer_candidates: set[tuple[str, ...]],
) -> list[str]:
    trimmed = [line.rstrip() for line in lines]
    nonempty = [line for line in trimmed if line.strip()]
    if not nonempty:
        return []
    for size in range(3, 0, -1):
        top = tuple(_normalize_candidate_line(line) for line in nonempty[:size])
        if top in header_candidates:
            drop = size
            removed = 0
            result: list[str] = []
            for line in trimmed:
                if line.strip() and removed < drop:
                    removed += 1
                    continue
                result.append(line)
            trimmed = result
            break
    nonempty = [line for line in trimmed if line.strip()]
    for size in range(3, 0, -1):
        bottom = tuple(_normalize_candidate_line(line) for line in nonempty[-size:])
        if bottom in footer_candidates:
            drop = size
            removed = 0
            result = []
            for line in reversed(trimmed):
                if line.strip() and removed < drop:
                    removed += 1
                    continue
                result.append(line)
            trimmed = list(reversed(result))
            break
    return trimmed


def _repeated_edge_candidates(pages: list[WorkingPage], *, edge: str) -> set[tuple[str, ...]]:
    counts: Counter[tuple[str, ...]] = Counter()
    for page in pages:
        lines = [line.strip() for line in page.lines if line.strip()]
        if len(lines) < 1:
            continue
        for size in range(1, min(3, len(lines)) + 1):
            candidate_lines = lines[:size] if edge == "top" else lines[-size:]
            normalized = tuple(_normalize_candidate_line(line) for line in candidate_lines)
            if any(not value for value in normalized):
                continue
            counts[normalized] += 1
    return {
        candidate
        for candidate, count in counts.items()
        if count >= 3 and not _looks_like_one_off_structural_candidate(candidate)
    }


def _looks_like_one_off_structural_candidate(candidate: tuple[str, ...]) -> bool:
    if not candidate:
        return True
    joined = " ".join(candidate)
    return joined.startswith("contents") or joined.startswith("introduction")


def _normalize_text(text: str) -> str:
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    for old, new in MOJIBAKE_REPLACEMENTS.items():
        cleaned = cleaned.replace(old, new)
    return cleaned


def _normalize_candidate_line(line: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", line.lower())).strip()


def _is_ocr_apology(text: str) -> bool:
    lowered = text.lower()
    return all(phrase in lowered for phrase in ("image provided", "text can be extracted")) or any(
        phrase in lowered for phrase in OCR_APOLOGY_PHRASES
    )


def _count_contents_lines(lines: list[str]) -> int:
    count = 0
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        if PAGE_NUMBER_TRAIL_RE.search(line):
            count += 1
            continue
        if line.startswith("SECTION ") or line.startswith("PART "):
            count += 1
            continue
        if INTRODUCTION_RE.match(line) or PREFACE_RE.match(line):
            count += 1
            continue
        if NUMBERED_TITLE_RE.match(line):
            count += 1
    return count


def _looks_like_contents_page(lines: list[str]) -> bool:
    meaningful = [line.strip() for line in lines if line.strip()]
    if not meaningful:
        return False

    contents_line_count = _count_contents_lines(meaningful)
    if "contents" in " ".join(line.lower() for line in meaningful) and contents_line_count >= 3:
        return True

    if contents_line_count < 3:
        return False

    short_structural_lines = sum(1 for line in meaningful if len(line) <= 80 and _looks_like_heading_line(line))
    long_prose_lines = sum(1 for line in meaningful if _looks_like_prose_line(line))
    return short_structural_lines >= max(3, len(meaningful) // 2) and long_prose_lines == 0


def _looks_like_title_page(lines: list[str]) -> bool:
    meaningful = [line.strip() for line in lines if line.strip()]
    if len(meaningful) < 2:
        return False
    short_lines = sum(1 for line in meaningful[:8] if len(line) <= 40)
    titleish = sum(1 for line in meaningful[:8] if _looks_like_heading_line(line))
    return short_lines >= 2 and titleish >= 2


def _collect_cover_title(lines: list[str]) -> str | None:
    title_lines: list[str] = []
    for line in (line.strip() for line in lines if line.strip()):
        lowered = line.lower()
        if lowered.startswith("edited") or lowered.startswith("by "):
            break
        if _looks_like_heading_line(line):
            title_lines.append(_humanize_heading(line))
        elif title_lines:
            break
        if len(title_lines) >= 6:
            break
    if not title_lines:
        return None
    return " ".join(title_lines).strip()


def _find_part_heading(lines: list[str]) -> str | None:
    for index, line in enumerate(lines):
        stripped = line.strip()
        match = PART_RE.match(stripped)
        if not match:
            continue
        subtitle_lines = _collect_following_heading_lines(lines, index + 1, allow_numbered=False)
        part_label = f"Part {_humanize_heading(match.group(1))}"
        if subtitle_lines:
            return f"{part_label}: {' '.join(_humanize_heading(line) for line in subtitle_lines)}"
        if match.group(2):
            return f"{part_label}: {_humanize_heading(match.group(2))}"
        return part_label
    return None


def _find_section_heading(lines: list[str]) -> str | None:
    for index, line in enumerate(lines):
        stripped = line.strip()
        match = SECTION_RE.match(stripped)
        if not match:
            continue
        subtitle_lines = _collect_following_heading_lines(lines, index + 1, allow_numbered=False)
        section_label = f"Section {_humanize_heading(match.group(1))}"
        if subtitle_lines:
            return f"{section_label}: {' '.join(_humanize_heading(line) for line in subtitle_lines)}"
        if match.group(2):
            return f"{section_label}: {_humanize_heading(match.group(2))}"
        return section_label
    return None


def _find_numbered_heading(lines: list[str]) -> str | None:
    nonempty_lines = [(index, line) for index, line in enumerate(lines) if line.strip()]
    for visible_index, (index, raw_line) in enumerate(nonempty_lines):
        if visible_index >= 6:
            break
        stripped = raw_line.strip()
        if not stripped:
            continue
        match = NUMBERED_TITLE_RE.match(stripped)
        if match and _looks_like_numbered_heading_candidate(stripped):
            return f"{match.group(1)}. {_humanize_heading(match.group(2))}"
        only_number = NUMBER_ONLY_RE.match(stripped)
        if only_number:
            subtitle_lines = _collect_following_heading_lines(lines, index + 1, allow_numbered=False)
            if subtitle_lines:
                return f"{only_number.group(1)}. {' '.join(_humanize_heading(line) for line in subtitle_lines)}"
    return None


def _find_frontmatter_heading(lines: list[str]) -> str | None:
    for line in lines[:8]:
        stripped = line.strip()
        if not stripped:
            continue
        if PREFACE_RE.match(stripped):
            return "Preface"
        if INTRODUCTION_RE.match(stripped):
            return "Introduction"
    return None


def _collect_following_heading_lines(lines: list[str], start: int, *, allow_numbered: bool = True) -> list[str]:
    collected: list[str] = []
    for line in lines[start:]:
        stripped = line.strip()
        if not stripped:
            if collected:
                break
            continue
        if not allow_numbered and (NUMBERED_TITLE_RE.match(stripped) or NUMBER_ONLY_RE.match(stripped)):
            break
        if not _looks_like_heading_line(stripped):
            break
        collected.append(stripped)
        if len(collected) >= 3:
            break
    return collected


def _heading_lines_for(lines: list[str], heading: str) -> list[str]:
    normalized_heading = _normalize_candidate_line(heading.replace(":", " "))
    collected: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            if collected:
                break
            continue
        if _looks_like_heading_line(stripped):
            collected.append(stripped)
            joined = _normalize_candidate_line(" ".join(collected).replace(":", " "))
            if joined and (joined == normalized_heading or normalized_heading.startswith(joined) or joined.startswith(normalized_heading)):
                continue
            if len(collected) > 1:
                collected.pop()
                break
            collected = []
            continue
        if collected:
            break
    return collected


def _strip_leading_heading_lines(lines: list[str], heading_lines: list[str]) -> list[str]:
    if not heading_lines:
        return lines
    remaining = list(lines)
    heading_queue = [line.strip() for line in heading_lines if line.strip()]
    while remaining and not remaining[0].strip():
        remaining.pop(0)
    while heading_queue and remaining:
        current = remaining[0].strip()
        expected = heading_queue[0]
        if _normalize_candidate_line(current) == _normalize_candidate_line(expected):
            heading_queue.pop(0)
            remaining.pop(0)
            while remaining and not remaining[0].strip():
                remaining.pop(0)
            continue
        break
    return remaining


def _looks_like_heading_line(line: str) -> bool:
    if len(line) > 80:
        return False
    if LISTISH_RE.match(line):
        return True
    if PART_RE.match(line) or SECTION_RE.match(line) or INTRODUCTION_RE.match(line):
        return True
    if NUMBERED_TITLE_RE.match(line) or NUMBER_ONLY_RE.match(line):
        return True
    if ALL_CAPS_TOKEN_RE.match(line):
        return True
    return bool(TITLEISH_RE.match(line) and len(line.split()) <= 10)


def _looks_like_numbered_heading_candidate(line: str) -> bool:
    if len(line) > 80:
        return False
    if _looks_like_prose_line(line):
        return False
    return True


def _looks_like_prose_line(line: str) -> bool:
    stripped = line.strip()
    if len(stripped) <= 80:
        return False
    lower = stripped.lower()
    return any(token in lower for token in (" the ", " and ", " of ", " to ", " with ", " that ", " which "))


def _humanize_heading(value: str) -> str:
    stripped = value.strip()
    if stripped.isupper():
        return stripped.title()
    return re.sub(r"\s{2,}", " ", stripped)


def _infer_title_from_pages(pages: list[WorkingPage]) -> str | None:
    for page in pages[:5]:
        title = _collect_cover_title(page.lines)
        if title:
            return title
    return None


def _infer_editor_from_pages(pages: list[WorkingPage]) -> str | None:
    pattern = re.compile(r"edited(?:\s+and.+?)?\s+by\s+(.+)$", re.IGNORECASE)
    for page in pages[:10]:
        combined_lines = [line.strip() for line in page.lines if line.strip()]
        for index, line in enumerate(combined_lines):
            match = pattern.search(line)
            if match:
                return match.group(1).strip().rstrip(".")
            if "edited" in line.lower() and index + 1 < len(combined_lines):
                joined = f"{line} {combined_lines[index + 1]}"
                match = pattern.search(joined)
                if match:
                    return match.group(1).strip().rstrip(".")
    return None
