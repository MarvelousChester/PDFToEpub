from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pypdf import PdfWriter

from pdf2epub.cleanup_pipeline import CleanBookArtifacts, build_clean_book_artifacts
from pdf2epub.converter import LocalConverter
from pdf2epub.models import BookMetadata, DocumentSection, PageMapEntry, StructuredBookDocument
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

    def test_convert_pdf_writes_clean_markdown_by_default_and_records_cleanup_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            pdf_path = temp_path / "book.pdf"
            self._write_pdf(pdf_path, page_count=3)
            fake_artifacts = self._fake_clean_artifacts()

            with mock.patch("pdf2epub.converter.OcrClient", FakeGlmOcrClient), mock.patch(
                "pdf2epub.converter.build_clean_book_artifacts",
                return_value=fake_artifacts,
            ) as build_clean_mock:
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

            clean_markdown_text = Path(manifest.clean_markdown_path).read_text(encoding="utf-8")
            saved_manifest = json.loads(Path(manifest.manifest_path).read_text(encoding="utf-8"))
            raw_markdown_text = build_clean_mock.call_args.args[0]

            self.assertEqual(clean_markdown_text, fake_artifacts.clean_markdown)
            self.assertIn("## Page 1", raw_markdown_text)
            self.assertIn("## Page 2", raw_markdown_text)
            self.assertIn("## Page 3", raw_markdown_text)
            self.assertLess(raw_markdown_text.index("## Page 1"), raw_markdown_text.index("## Page 2"))
            self.assertLess(raw_markdown_text.index("## Page 2"), raw_markdown_text.index("## Page 3"))
            self.assertFalse(manifest.raw_markdown_path)
            self.assertEqual(manifest.chunk_count, 2)
            self.assertAlmostEqual(manifest.average_page_confidence_score or 0.0, 0.7667, places=4)
            self.assertEqual(saved_manifest["metadata"]["chunks"][0]["start_page"], 1)
            self.assertEqual(saved_manifest["metadata"]["chunks"][1]["start_page"], 3)
            self.assertEqual(saved_manifest["clean_markdown_path"], manifest.clean_markdown_path)
            self.assertEqual(saved_manifest["raw_markdown_path"], "")
            self.assertEqual(saved_manifest["cleanup_warnings"], ["Cleanup warning"])
            self.assertEqual(saved_manifest["cleanup_page_map"][0]["section_title"], "Clean Chapter")
            self.assertEqual(saved_manifest["metadata"]["cleanup_summary"]["body_section_count"], 1)

    def test_convert_pdf_only_writes_raw_markdown_when_requested(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            pdf_path = temp_path / "book.pdf"
            self._write_pdf(pdf_path, page_count=3)

            with mock.patch("pdf2epub.converter.OcrClient", FakeGlmOcrClient):
                converter = LocalConverter(self.settings)
                manifest = converter.convert_pdf(
                    pdf_path=pdf_path,
                    out=temp_path / "out",
                    title="Collected Pages",
                    author="Tester",
                    chunk_pages=2,
                    max_chunk_bytes=10 * 1024 * 1024,
                    save_markdown=True,
                    save_raw_markdown=True,
                    save_manifest=True,
                )

            self.assertTrue(Path(manifest.clean_markdown_path).exists())
            self.assertTrue(Path(manifest.raw_markdown_path).exists())
            self.assertIn("## Page 1", Path(manifest.raw_markdown_path).read_text(encoding="utf-8"))
            self.assertNotIn("## Page 1", Path(manifest.clean_markdown_path).read_text(encoding="utf-8"))

    def test_integrated_cleanup_matches_standalone_cleanup_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            pdf_path = temp_path / "book.pdf"
            self._write_pdf(pdf_path, page_count=3)

            with mock.patch("pdf2epub.converter.OcrClient", FakeGlmOcrClient):
                converter = LocalConverter(self.settings)
                manifest = converter.convert_pdf(
                    pdf_path=pdf_path,
                    out=temp_path / "out",
                    title="Collected Pages",
                    author="Tester",
                    chunk_pages=2,
                    max_chunk_bytes=10 * 1024 * 1024,
                    save_markdown=True,
                    save_raw_markdown=True,
                    save_manifest=False,
                )

            standalone_artifacts = build_clean_book_artifacts(
                Path(manifest.raw_markdown_path).read_text(encoding="utf-8"),
                manifest_data={
                    "source_pdf": str(pdf_path.resolve()),
                    "title": "Collected Pages",
                    "author": "Tester",
                },
                overrides={"title": "Collected Pages", "author": "Tester"},
                source_name=pdf_path.name,
            )

            self.assertEqual(
                Path(manifest.clean_markdown_path).read_text(encoding="utf-8"),
                standalone_artifacts.clean_markdown,
            )

    @staticmethod
    def _fake_clean_artifacts() -> CleanBookArtifacts:
        return CleanBookArtifacts(
            document=StructuredBookDocument(
                metadata=BookMetadata(title="Collected Pages", author="Tester"),
                body_sections=[
                    DocumentSection(
                        title="Clean Chapter",
                        level=2,
                        kind="body",
                        markdown="<!-- source_page: 1 -->\n\nClean body.",
                        source_pages=[1],
                    )
                ],
                page_map=[
                    PageMapEntry(
                        source_page=1,
                        classification="body",
                        section_title="Clean Chapter",
                    )
                ],
                warnings=["Cleanup warning"],
            ),
            clean_markdown="## Clean Chapter\n\n<!-- source_page: 1 -->\n\nClean body.\n",
            epub_bytes=b"clean-epub",
        )

    @staticmethod
    def _write_pdf(path: Path, *, page_count: int) -> None:
        writer = PdfWriter()
        for _ in range(page_count):
            writer.add_blank_page(width=200, height=200)
        with path.open("wb") as handle:
            writer.write(handle)


if __name__ == "__main__":
    unittest.main()
