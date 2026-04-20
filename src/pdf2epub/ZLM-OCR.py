from __future__ import annotations

import base64
import re
from typing import Any

import fitz
import httpx

from pdf2epub.settings import Settings


CODE_FENCE_RE = re.compile(r"^```(?:markdown|md|text)?\s*|\s*```$", re.IGNORECASE)


class OcrClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._endpoint = f"{self._settings.ollama_base_url.rstrip('/')}/api/generate"
        self._timeout_seconds = max(self._settings.ocr_timeout_ms, 1) / 1000
        self._render_scale = max(self._settings.ocr_render_dpi, 72) / 72

    def process_pdf(self, filename: str, content: bytes) -> dict[str, Any]:
        if not content:
            raise ValueError("pdf chunk is empty")

        try:
            document = fitz.open(stream=content, filetype="pdf")
        except Exception as exc:  # pragma: no cover - fitz uses multiple exception types.
            raise RuntimeError(f"Failed to open PDF chunk '{filename}' for OCR: {exc}") from exc

        try:
            pages: list[dict[str, Any]] = []
            for index, page in enumerate(document):
                png_bytes, width, height = self._render_page(page)
                markdown = self._process_image(page_number=index + 1, image_bytes=png_bytes)
                pages.append(
                    {
                        "index": index,
                        "markdown": markdown,
                        "images": [],
                        "dimensions": {"width": width, "height": height},
                    }
                )
        finally:
            document.close()

        return {
            "model": self._settings.ocr_model,
            "pages": pages,
            "source_filename": filename,
            "backend": "ollama",
        }

    def _render_page(self, page: Any) -> tuple[bytes, int, int]:
        pixmap = page.get_pixmap(matrix=fitz.Matrix(self._render_scale, self._render_scale), alpha=False)
        return pixmap.tobytes("png"), int(pixmap.width), int(pixmap.height)

    def _process_image(self, *, page_number: int, image_bytes: bytes) -> str:
        encoded_image = base64.b64encode(image_bytes).decode("ascii")
        body = {
            "model": self._settings.ocr_model,
            "prompt": self._settings.ocr_prompt,
            "images": [encoded_image],
            "stream": False,
        }

        try:
            response = httpx.post(
                self._endpoint,
                json=body,
                timeout=self._timeout_seconds,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                "Ollama OCR request failed for "
                f"page {page_number} with status {exc.response.status_code}: {self._response_text(exc.response)}"
            ) from exc
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Ollama OCR request failed for page {page_number}: {exc}") from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError(f"Ollama OCR response for page {page_number} was not valid JSON") from exc

        text = payload.get("response")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Ollama OCR response for page {page_number} did not include any OCR text")

        return self._normalize_markdown(text)

    @staticmethod
    def _normalize_markdown(value: str) -> str:
        cleaned = CODE_FENCE_RE.sub("", value).strip()
        return cleaned if cleaned else value.strip()

    @staticmethod
    def _response_text(response: httpx.Response) -> str:
        text = response.text.strip()
        return text[:1000] if text else "<empty response body>"


ZlmOcrClient = OcrClient
