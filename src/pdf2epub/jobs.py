from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from pdf2epub.epub_builder import build_epub_bytes
from pdf2epub.markdown_normalizer import normalize_ocr_to_markdown
from pdf2epub.mistral_ocr import MistralOcrClient
from pdf2epub.models import JobManifest, JobStatus
from pdf2epub.queue import TaskQueue
from pdf2epub.settings import Settings
from pdf2epub.storage import JobStorage


class JobService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._storage = JobStorage(settings)
        self._ocr = MistralOcrClient(settings)

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def _sanitize_filename(filename: str) -> str:
        return Path(filename).name or "document.pdf"

    @staticmethod
    def _default_title(filename: str) -> str:
        return Path(filename).stem.replace("_", " ").replace("-", " ").strip() or "Untitled"

    def submit_job(
        self,
        *,
        filename: str,
        content: bytes,
        content_type: str,
        title: str | None,
        author: str | None,
    ) -> JobManifest:
        safe_filename = self._sanitize_filename(filename)
        job_id = str(uuid4())
        source_object = self._storage.upload_source(job_id, safe_filename, content, content_type)
        manifest = JobManifest(
            job_id=job_id,
            status=JobStatus.QUEUED,
            title=title or self._default_title(safe_filename),
            author=author or None,
            source_filename=safe_filename,
            source_content_type=content_type,
            source_object=source_object,
            source_bytes=len(content),
            mistral_model=self._settings.mistral_model,
        )
        self._storage.write_manifest(manifest)
        task_name = TaskQueue(self._settings).enqueue_conversion(job_id)
        manifest.metadata["cloud_task_name"] = task_name
        manifest.updated_at = self._now()
        self._storage.write_manifest(manifest)
        return manifest

    def get_job(self, job_id: str) -> JobManifest:
        return self._storage.read_manifest(job_id)

    def process_job(self, job_id: str) -> JobManifest:
        manifest = self._storage.read_manifest(job_id)
        if manifest.status is JobStatus.SUCCEEDED:
            return manifest

        manifest.status = JobStatus.RUNNING
        manifest.error = None
        manifest.updated_at = self._now()
        self._storage.write_manifest(manifest)

        try:
            source_bytes = self._storage.download_bytes(manifest.source_object)
            ocr_payload = self._ocr.process_pdf(manifest.source_filename, source_bytes)
            markdown_text, metadata = normalize_ocr_to_markdown(ocr_payload)
            manifest.markdown_object = self._storage.upload_markdown(job_id, markdown_text)
            manifest.metadata.update(metadata)

            epub_bytes = build_epub_bytes(markdown_text, manifest.title, manifest.author, manifest.job_id)
            manifest.epub_object = self._storage.upload_epub(job_id, epub_bytes)

            manifest.status = JobStatus.SUCCEEDED
            manifest.updated_at = self._now()
            self._storage.write_manifest(manifest)
            return manifest
        except Exception as exc:
            manifest.status = JobStatus.FAILED
            manifest.error = str(exc)
            manifest.updated_at = self._now()
            self._storage.write_manifest(manifest)
            raise
