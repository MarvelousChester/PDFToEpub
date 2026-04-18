from __future__ import annotations

from io import BytesIO
from typing import Any

from mistralai import Mistral

from pdf2epub.settings import Settings


def _to_plain_data(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, list):
        return [_to_plain_data(item) for item in value]
    if isinstance(value, dict):
        return {key: _to_plain_data(item) for key, item in value.items()}
    return value


class MistralOcrClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def process_pdf(self, filename: str, content: bytes) -> dict[str, Any]:
        if not self._settings.mistral_api_key:
            raise RuntimeError("MISTRAL_API_KEY is required for OCR processing")

        with Mistral(api_key=self._settings.mistral_api_key) as client:
            upload = client.files.upload(
                file={"file_name": filename, "content": BytesIO(content)},
                purpose="ocr",
                visibility="workspace",
            )
            file_id = getattr(upload, "id")
            try:
                signed = client.files.get_signed_url(file_id=file_id, expiry=1)
                response = client.ocr.process(
                    model=self._settings.mistral_model,
                    document={"type": "document_url", "document_url": getattr(signed, "url")},
                    table_format="html",
                    extract_header=True,
                    extract_footer=True,
                    confidence_scores_granularity="page",
                )
                return _to_plain_data(response)
            finally:
                client.files.delete(file_id=file_id)

