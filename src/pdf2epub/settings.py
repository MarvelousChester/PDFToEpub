from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv


load_dotenv()


@dataclass(frozen=True)
class Settings:
    app_component: str
    google_cloud_project: str
    region: str
    bucket_name: str
    queue_name: str
    worker_url: str
    tasks_invoker_service_account: str
    mistral_api_key: str
    mistral_model: str
    max_pdf_bytes: int


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        app_component=_env("APP_COMPONENT", "api"),
        google_cloud_project=_env("GOOGLE_CLOUD_PROJECT"),
        region=_env("GCP_REGION", "northamerica-northeast2"),
        bucket_name=_env("PDF2EPUB_BUCKET"),
        queue_name=_env("PDF2EPUB_QUEUE", "pdf2epub-jobs"),
        worker_url=_env("PDF2EPUB_WORKER_URL"),
        tasks_invoker_service_account=_env("PDF2EPUB_TASKS_INVOKER_SERVICE_ACCOUNT"),
        mistral_api_key=_env("MISTRAL_API_KEY"),
        mistral_model=_env("MISTRAL_MODEL", "mistral-ocr-latest"),
        max_pdf_bytes=int(_env("PDF2EPUB_MAX_PDF_BYTES", str(50 * 1024 * 1024))),
    )
