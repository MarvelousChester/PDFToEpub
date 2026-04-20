from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pypdf import PdfWriter

from pdf2epub.converter import LocalConverter
from pdf2epub.settings import Settings


class FakeGlmOcrClient:
    def __init__(self, _settings: Settings) -> None:
        pass

    def process_pdf(self, filename: str, _content: bytes) -> dict:
        if filename.endswith("0001-0002.pdf"):
            return {
                "pages": [
                    {
                        "index": 0,
                        "markdown": "Alpha",
                        "images": [],
                        "dimensions": None,
                        "confidence_scores": {"average_page_confidence_score": 0.8},
                    },
                    {
                        "index": 1,
                        "markdown": "Beta",
                        "images": [],
                        "dimensions": None,
                        "confidence_scores": {"average_page_confidence_score": 0.6},
                    },
                ],
                "model": "glm-ocr:latest",
            }

        return {
            "pages": [
                {
                    "index": 0,
                    "markdown": "Gamma",
                    "images": [],
                    "dimensions": None,
                    "confidence_scores": {"average_page_confidence_score": 0.9},
                }
            ],
            "model": "glm-ocr:latest",
        }


class LocalConverterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = Settings(
            google_cloud_project="",
            vertex_ai_region="",
            ocr_model="glm-ocr:latest",
            max_pdf_bytes=512 * 1024 * 1024,
            ocr_max_chunk_pages=30,
            ocr_max_chunk_bytes=7 * 1024 * 1024,
            ocr_timeout_ms=300000,
        )

    def test_convert_pdf_offsets_pages_and_aggregates_confidence(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            pdf_path = temp_path / "book.pdf"
            self._write_pdf(pdf_path, page_count=3)

            with mock.patch("pdf2epub.converter.OcrClient", FakeGlmOcrClient), mock.patch(
                "pdf2epub.converter.build_epub_bytes",
                return_value=b"epub-bytes",
            ):
                converter = LocalConverter(self.settings)
                manifest = converter.convert_pdf(
                    pdf_path=pdf_path,
                    out=temp_path / "out",
                    title="Collected Pages",
                    author="Tester",
                    chunk_pages=2,
                    max_chunk_bytes=10 * 1024 * 1024,
                    save_markdown=True,
                    save_manifest=True,
                )

            markdown_text = Path(manifest.markdown_path).read_text(encoding="utf-8")
            saved_manifest = json.loads(Path(manifest.manifest_path).read_text(encoding="utf-8"))

            self.assertIn("## Page 1", markdown_text)
            self.assertIn("## Page 2", markdown_text)
            self.assertIn("## Page 3", markdown_text)
            self.assertLess(markdown_text.index("## Page 1"), markdown_text.index("## Page 2"))
            self.assertLess(markdown_text.index("## Page 2"), markdown_text.index("## Page 3"))
            self.assertEqual(manifest.chunk_count, 2)
            self.assertAlmostEqual(manifest.average_page_confidence_score or 0.0, 0.7667, places=4)
            self.assertEqual(saved_manifest["metadata"]["chunks"][0]["start_page"], 1)
            self.assertEqual(saved_manifest["metadata"]["chunks"][1]["start_page"], 3)

    @staticmethod
    def _write_pdf(path: Path, *, page_count: int) -> None:
        writer = PdfWriter()
        for _ in range(page_count):
            writer.add_blank_page(width=200, height=200)
        with path.open("wb") as handle:
            writer.write(handle)


if __name__ == "__main__":
    unittest.main()
