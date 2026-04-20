from __future__ import annotations

import base64
import unittest
from unittest import mock

import httpx

from pdf2epub.ocr_client import OcrClient
from pdf2epub.settings import Settings


class FakePixmap:
    def __init__(self, payload: bytes, *, width: int = 800, height: int = 1200) -> None:
        self._payload = payload
        self.width = width
        self.height = height

    def tobytes(self, fmt: str) -> bytes:
        if fmt != "png":
            raise AssertionError(f"unexpected pixmap format: {fmt}")
        return self._payload


class FakePage:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def get_pixmap(self, *, matrix: object, alpha: bool) -> FakePixmap:
        if alpha:
            raise AssertionError("expected alpha=False")
        return FakePixmap(self._payload)


class FakeDocument:
    def __init__(self, payloads: list[bytes]) -> None:
        self._pages = [FakePage(payload) for payload in payloads]
        self.closed = False

    def __iter__(self):
        return iter(self._pages)

    def close(self) -> None:
        self.closed = True


class GlmOcrClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = Settings(
            google_cloud_project="",
            vertex_ai_region="",
            ocr_model="glm-ocr:latest",
            max_pdf_bytes=512 * 1024 * 1024,
            ocr_max_chunk_pages=30,
            ocr_max_chunk_bytes=7 * 1024 * 1024,
            ocr_timeout_ms=300000,
            ollama_base_url="http://127.0.0.1:11434",
            ocr_prompt="Text Recognition:",
            ocr_render_dpi=144,
        )

    @mock.patch("pdf2epub.ocr_client.httpx.post")
    @mock.patch("pdf2epub.ocr_client.fitz.open")
    def test_process_pdf_renders_each_page_and_calls_ollama_generate(
        self,
        mock_fitz_open: mock.Mock,
        mock_post: mock.Mock,
    ) -> None:
        document = FakeDocument([b"page-one-png", b"page-two-png"])
        mock_fitz_open.return_value = document

        mock_post.side_effect = [
            self._response({"response": "Alpha", "model": "glm-ocr:latest"}),
            self._response({"response": "```markdown\nBeta\n```", "model": "glm-ocr:latest"}),
        ]

        client = OcrClient(self.settings)
        payload = client.process_pdf("sample.pdf", b"%PDF")

        self.assertEqual(payload["model"], "glm-ocr:latest")
        self.assertEqual(len(payload["pages"]), 2)
        self.assertEqual(payload["pages"][0]["markdown"], "Alpha")
        self.assertEqual(payload["pages"][1]["markdown"], "Beta")
        self.assertTrue(document.closed)

        first_call = mock_post.call_args_list[0]
        self.assertEqual(first_call.args[0], "http://127.0.0.1:11434/api/generate")
        self.assertEqual(first_call.kwargs["timeout"], 300.0)
        body = first_call.kwargs["json"]
        self.assertEqual(body["model"], "glm-ocr:latest")
        self.assertEqual(body["prompt"], "Text Recognition:")
        self.assertFalse(body["stream"])
        self.assertEqual(base64.b64decode(body["images"][0]), b"page-one-png")

    @mock.patch("pdf2epub.ocr_client.httpx.post")
    @mock.patch("pdf2epub.ocr_client.fitz.open")
    def test_process_pdf_surfaces_http_errors(self, mock_fitz_open: mock.Mock, mock_post: mock.Mock) -> None:
        mock_fitz_open.return_value = FakeDocument([b"page-one-png"])
        request = httpx.Request("POST", "http://127.0.0.1:11434/api/generate")
        response = httpx.Response(500, request=request, text="boom")
        mock_http_response = mock.Mock(spec=httpx.Response)
        mock_http_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "server error",
            request=request,
            response=response,
        )
        mock_http_response.text = response.text
        mock_post.return_value = mock_http_response

        client = OcrClient(self.settings)

        with self.assertRaisesRegex(RuntimeError, "status 500"):
            client.process_pdf("sample.pdf", b"%PDF")

    @mock.patch("pdf2epub.ocr_client.httpx.post")
    @mock.patch("pdf2epub.ocr_client.fitz.open")
    def test_process_pdf_rejects_empty_model_output(self, mock_fitz_open: mock.Mock, mock_post: mock.Mock) -> None:
        mock_fitz_open.return_value = FakeDocument([b"page-one-png"])
        mock_post.return_value = self._response({"response": "   ", "model": "glm-ocr:latest"})

        client = OcrClient(self.settings)

        with self.assertRaisesRegex(ValueError, "OCR text"):
            client.process_pdf("sample.pdf", b"%PDF")

    @staticmethod
    def _response(payload: dict[str, str]) -> mock.Mock:
        response = mock.Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = payload
        response.text = ""
        return response


if __name__ == "__main__":
    unittest.main()
