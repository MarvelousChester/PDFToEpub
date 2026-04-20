from __future__ import annotations

import json
from pathlib import Path

import typer
from dotenv import load_dotenv

from pdf2epub.converter import LocalConverter
from pdf2epub.settings import get_settings


app = typer.Typer(help="Convert local PDFs to EPUB using GLM-OCR on Ollama.")
load_dotenv()


@app.command()
def convert(
    pdf_path: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
    out: Path | None = typer.Option(None, "--out", help="Output EPUB path or directory."),
    title: str | None = typer.Option(None, "--title"),
    author: str | None = typer.Option(None, "--author"),
    editor: str | None = typer.Option(None, "--editor"),
    publisher: str | None = typer.Option(None, "--publisher"),
    language: str | None = typer.Option(None, "--language"),
    rights: str | None = typer.Option(None, "--rights"),
    pubdate: str | None = typer.Option(None, "--pubdate"),
    isbn: str | None = typer.Option(None, "--isbn"),
    chunk_pages: int | None = typer.Option(None, "--chunk-pages", min=1),
    max_chunk_bytes: int | None = typer.Option(None, "--max-chunk-bytes", min=1),
    save_markdown: bool = typer.Option(True, "--save-markdown/--no-save-markdown"),
    save_raw_markdown: bool = typer.Option(False, "--save-raw-markdown/--no-save-raw-markdown"),
    save_manifest: bool = typer.Option(True, "--save-manifest/--no-save-manifest"),
) -> None:
    settings = get_settings()
    converter = LocalConverter(settings)
    result = converter.convert_pdf(
        pdf_path=pdf_path,
        out=out,
        title=title,
        author=author,
        editor=editor,
        publisher=publisher,
        language=language,
        rights=rights,
        pubdate=pubdate,
        isbn=isbn,
        chunk_pages=chunk_pages,
        max_chunk_bytes=max_chunk_bytes,
        save_markdown=save_markdown,
        save_raw_markdown=save_raw_markdown,
        save_manifest=save_manifest,
        progress_callback=typer.echo,
    )
    typer.echo(json.dumps(result.model_dump(mode="json"), indent=2, sort_keys=True))


if __name__ == "__main__":
    app()
