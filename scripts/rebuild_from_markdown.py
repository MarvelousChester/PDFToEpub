from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from uuid import uuid4


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from pdf2epub.epub_builder import build_epub_from_document
from pdf2epub.markdown_cleanup import clean_markdown_document, render_clean_markdown


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Clean OCR markdown and rebuild it into an EPUB.")
    parser.add_argument("--markdown", required=True, type=Path, help="Path to OCR-generated markdown.")
    parser.add_argument("--manifest", type=Path, help="Optional source manifest JSON.")
    parser.add_argument("--out-dir", type=Path, help="Output directory. Defaults to the markdown directory.")
    parser.add_argument("--title")
    parser.add_argument("--author")
    parser.add_argument("--editor")
    parser.add_argument("--publisher")
    parser.add_argument("--language")
    parser.add_argument("--rights")
    parser.add_argument("--pubdate")
    parser.add_argument("--isbn")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    markdown_path = args.markdown.resolve()
    out_dir = (args.out_dir or markdown_path.parent).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    markdown_text = markdown_path.read_text(encoding="utf-8")
    manifest_data = _load_manifest(args.manifest.resolve()) if args.manifest else None
    overrides = {
        "title": args.title,
        "author": args.author,
        "editor": args.editor,
        "publisher": args.publisher,
        "language": args.language,
        "rights": args.rights,
        "pubdate": args.pubdate,
        "isbn": args.isbn,
    }

    document = clean_markdown_document(
        markdown_text,
        manifest_data=manifest_data,
        overrides=overrides,
        source_name=markdown_path.name,
    )
    cleaned_markdown = render_clean_markdown(document)
    epub_bytes = build_epub_from_document(document, str(uuid4()))

    stem = markdown_path.stem
    markdown_out = out_dir / f"{stem}.clean.md"
    manifest_out = out_dir / f"{stem}.clean.json"
    epub_out = out_dir / f"{stem}.clean.epub"

    markdown_out.write_text(cleaned_markdown, encoding="utf-8")
    epub_out.write_bytes(epub_bytes)

    manifest_payload = document.model_dump(mode="json")
    manifest_payload["markdown_path"] = str(markdown_out)
    manifest_payload["epub_path"] = str(epub_out)
    manifest_payload["source_markdown_path"] = str(markdown_path)
    if args.manifest:
        manifest_payload["source_manifest_path"] = str(args.manifest.resolve())
    manifest_out.write_text(json.dumps(manifest_payload, indent=2, sort_keys=True), encoding="utf-8")

    print(json.dumps({"markdown_path": str(markdown_out), "manifest_path": str(manifest_out), "epub_path": str(epub_out)}, indent=2))
    return 0


def _load_manifest(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    raise SystemExit(main())
