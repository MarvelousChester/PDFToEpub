from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pypdf import PdfWriter
from typer.testing import CliRunner

from pdf2epub.cli import app
from pdf2epub.settings import Settings


class FakeGlmOcrClient:
    def __init__(self, _settings: Settings) -> None:
        pass

    def process_pdf(self, _filename: str, _content: bytes) -> dict:
        return {
            "pages": [
                {
                    "index": 0,
                    "markdown": "CLI page",
                    "images": [],
                    "dimensions": None,
                    "confidence_scores": {"average_page_confidence_score": 0.95},
                }
            ],
            "model": "glm-ocr:latest",
        }


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = CliRunner()
        self.settings = Settings(
            google_cloud_project="",
            vertex_ai_region="",
            ocr_model="glm-ocr:latest",
            max_pdf_bytes=512 * 1024 * 1024,
            ocr_max_chunk_pages=30,
            ocr_max_chunk_bytes=7 * 1024 * 1024,
            ocr_timeout_ms=300000,
        )

    def test_convert_command_writes_clean_outputs_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            pdf_path = temp_path / "book.pdf"
            out_dir = temp_path / "downloads"
            self._write_pdf(pdf_path)

            with mock.patch("pdf2epub.cli.get_settings", return_value=self.settings), mock.patch(
                "pdf2epub.converter.OcrClient",
                FakeGlmOcrClient,
            ):
                result = self.runner.invoke(
                    app,
                    [str(pdf_path), "--out", str(out_dir), "--title", "CLI Book"],
                )

            self.assertEqual(result.exit_code, 0, msg=result.output)
            self.assertIn('"title": "CLI Book"', result.output)
            self.assertIn('"clean_markdown_path":', result.output)
            self.assertIn('"raw_markdown_path": ""', result.output)
            self.assertTrue((out_dir / "CLI Book.epub").exists())
            self.assertTrue((out_dir / "CLI Book.md").exists())
            self.assertFalse((out_dir / "CLI Book.raw.md").exists())

    def test_convert_command_writes_raw_markdown_when_requested(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            pdf_path = temp_path / "book.pdf"
            out_dir = temp_path / "downloads"
            self._write_pdf(pdf_path)

            with mock.patch("pdf2epub.cli.get_settings", return_value=self.settings), mock.patch(
                "pdf2epub.converter.OcrClient",
                FakeGlmOcrClient,
            ):
                result = self.runner.invoke(
                    app,
                    [str(pdf_path), "--out", str(out_dir), "--title", "CLI Book", "--save-raw-markdown"],
                )

            self.assertEqual(result.exit_code, 0, msg=result.output)
            self.assertTrue((out_dir / "CLI Book.md").exists())
            self.assertTrue((out_dir / "CLI Book.raw.md").exists())

    @staticmethod
    def _write_pdf(path: Path) -> None:
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        with path.open("wb") as handle:
            writer.write(handle)


if __name__ == "__main__":
    unittest.main()
