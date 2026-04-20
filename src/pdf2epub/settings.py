from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv


load_dotenv()


@dataclass(frozen=True)
class Settings:
    google_cloud_project: str
    vertex_ai_region: str
    ocr_model: str
    max_pdf_bytes: int
    ocr_max_chunk_pages: int
    ocr_max_chunk_bytes: int
    ocr_timeout_ms: int
    ollama_base_url: str = "http://127.0.0.1:11434"
    ocr_prompt: str = "Text Recognition:"
    ocr_render_dpi: int = 144


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _env_any(*names: str, default: str = "") -> str:
    for name in names:
        value = os.getenv(name)
        if value is not None:
            return value.strip()
    return default


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        google_cloud_project=_env_any("GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_PROJECT_ID"),
        vertex_ai_region=_env_any("VERTEX_AI_REGION", "GOOGLE_CLOUD_REGION", default="us-central1"),
        ocr_model=_env_any("OLLAMA_MODEL", "PDF2EPUB_OCR_MODEL", default="glm-ocr:latest"),
        max_pdf_bytes=int(_env("PDF2EPUB_MAX_PDF_BYTES", str(512 * 1024 * 1024))),
        ocr_max_chunk_pages=int(_env("PDF2EPUB_OCR_MAX_CHUNK_PAGES", "30")),
        ocr_max_chunk_bytes=int(_env("PDF2EPUB_OCR_MAX_CHUNK_BYTES", str(7 * 1024 * 1024))),
        ocr_timeout_ms=int(_env("PDF2EPUB_OCR_TIMEOUT_MS", "300000")),
        ollama_base_url=_env_any("OLLAMA_BASE_URL", "PDF2EPUB_OCR_BASE_URL", default="http://127.0.0.1:11434"),
        ocr_prompt=_env("PDF2EPUB_OCR_PROMPT", "Text Recognition:"),
        ocr_render_dpi=int(_env("PDF2EPUB_OCR_RENDER_DPI", "144")),
    )
