from __future__ import annotations

import re
from typing import Any


TABLE_TOKEN_RE = re.compile(r"\[(tbl-\d+\.(?:html|md))\]\([^)]+\)")


def _strip_section(content: str, section: str | None) -> str:
    if not section:
        return content.strip()
    cleaned = content.replace(section, "").strip()
    return cleaned if cleaned else content.strip()


def _inline_tables(markdown_text: str, tables: list[dict[str, Any]] | None) -> str:
    if not tables:
        return markdown_text
    table_map: dict[str, str] = {}
    for index, table in enumerate(tables):
        html = table.get("html")
        markdown_value = table.get("markdown")
        token = table.get("file_name") or f"tbl-{index}.html"
        table_map[token] = html or markdown_value or ""

    def replace(match: re.Match[str]) -> str:
        return table_map.get(match.group(1), match.group(0))

    return TABLE_TOKEN_RE.sub(replace, markdown_text)


def normalize_ocr_to_markdown(ocr_payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    pages = ocr_payload.get("pages", [])
    normalized_pages: list[str] = []
    average_confidence: list[float] = []

    for page in pages:
        markdown_text = str(page.get("markdown") or "").strip()
        markdown_text = _strip_section(markdown_text, page.get("header"))
        markdown_text = _strip_section(markdown_text, page.get("footer"))
        markdown_text = _inline_tables(markdown_text, page.get("tables"))

        if not markdown_text.startswith("#"):
            markdown_text = f"## Page {page.get('index', len(normalized_pages)) + 1}\n\n{markdown_text}"

        normalized_pages.append(markdown_text.strip())

        confidence = page.get("confidence_scores") or {}
        value = confidence.get("average_page_confidence_score")
        if isinstance(value, (int, float)):
            average_confidence.append(float(value))

    metadata = {
        "page_count": len(pages),
        "average_page_confidence_score": round(sum(average_confidence) / len(average_confidence), 4)
        if average_confidence
        else None,
        "model": ocr_payload.get("model"),
    }
    markdown_output = "\n\n<!-- pagebreak -->\n\n".join(part for part in normalized_pages if part)
    return markdown_output.strip() + "\n", metadata

