from __future__ import annotations

import json
from typing import Any

from google.cloud import storage

from pdf2epub.models import ArtifactKind, JobManifest
from pdf2epub.settings import Settings


class JobStorage:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = storage.Client(project=settings.google_cloud_project or None)
        self._bucket = self._client.bucket(settings.bucket_name)

    @staticmethod
    def source_blob_name(job_id: str, filename: str) -> str:
        return f"jobs/{job_id}/source/{filename}"

    @staticmethod
    def markdown_blob_name(job_id: str) -> str:
        return f"jobs/{job_id}/content.md"

    @staticmethod
    def epub_blob_name(job_id: str) -> str:
        return f"jobs/{job_id}/book.epub"

    @staticmethod
    def manifest_blob_name(job_id: str) -> str:
        return f"jobs/{job_id}/manifest.json"

    def upload_source(self, job_id: str, filename: str, data: bytes, content_type: str) -> str:
        blob_name = self.source_blob_name(job_id, filename)
        self._bucket.blob(blob_name).upload_from_string(data, content_type=content_type)
        return blob_name

    def upload_markdown(self, job_id: str, content: str) -> str:
        blob_name = self.markdown_blob_name(job_id)
        self._bucket.blob(blob_name).upload_from_string(content, content_type="text/markdown; charset=utf-8")
        return blob_name

    def upload_epub(self, job_id: str, data: bytes) -> str:
        blob_name = self.epub_blob_name(job_id)
        self._bucket.blob(blob_name).upload_from_string(data, content_type="application/epub+zip")
        return blob_name

    def write_manifest(self, manifest: JobManifest) -> None:
        blob = self._bucket.blob(self.manifest_blob_name(manifest.job_id))
        blob.upload_from_string(
            json.dumps(manifest.model_dump(mode="json"), indent=2, sort_keys=True),
            content_type="application/json",
        )

    def read_manifest(self, job_id: str) -> JobManifest:
        blob = self._bucket.blob(self.manifest_blob_name(job_id))
        payload = json.loads(blob.download_as_bytes())
        return JobManifest.model_validate(payload)

    def download_bytes(self, blob_name: str) -> bytes:
        return self._bucket.blob(blob_name).download_as_bytes()

    def download_text(self, blob_name: str) -> str:
        return self.download_bytes(blob_name).decode("utf-8")

    def artifact_blob_name(self, manifest: JobManifest, kind: ArtifactKind) -> str:
        if kind is ArtifactKind.MANIFEST:
            return self.manifest_blob_name(manifest.job_id)
        if kind is ArtifactKind.MARKDOWN:
            if not manifest.markdown_object:
                raise FileNotFoundError("markdown artifact is not available")
            return manifest.markdown_object
        if kind is ArtifactKind.EPUB:
            if not manifest.epub_object:
                raise FileNotFoundError("epub artifact is not available")
            return manifest.epub_object
        raise ValueError(f"unsupported artifact kind: {kind}")

    def download_artifact(self, manifest: JobManifest, kind: ArtifactKind) -> tuple[bytes, str, str]:
        blob_name = self.artifact_blob_name(manifest, kind)
        blob = self._bucket.blob(blob_name)
        data = blob.download_as_bytes()
        if kind is ArtifactKind.MANIFEST:
            return data, "application/json", f"{manifest.job_id}-manifest.json"
        if kind is ArtifactKind.MARKDOWN:
            return data, "text/markdown; charset=utf-8", f"{manifest.title}.md"
        return data, "application/epub+zip", f"{manifest.title}.epub"

