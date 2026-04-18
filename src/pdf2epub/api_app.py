from __future__ import annotations

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from pdf2epub.jobs import JobService
from pdf2epub.models import ArtifactKind, CreateJobResponse
from pdf2epub.settings import get_settings
from pdf2epub.storage import JobStorage


settings = get_settings()
job_service = JobService(settings)
storage = JobStorage(settings)
app = FastAPI(title="PDF to EPUB API", version="0.1.0")


@app.get("/healthz")
async def healthcheck() -> dict[str, str]:
    return {"status": "ok", "component": "api"}


@app.post("/jobs", response_model=CreateJobResponse)
async def create_job(
    pdf: UploadFile = File(...),
    title: str | None = Form(default=None),
    author: str | None = Form(default=None),
) -> CreateJobResponse:
    if not pdf.filename:
        raise HTTPException(status_code=400, detail="pdf filename is required")
    if not pdf.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="only .pdf uploads are supported")

    payload = await pdf.read()
    if not payload:
        raise HTTPException(status_code=400, detail="uploaded pdf is empty")
    if len(payload) > settings.max_pdf_bytes:
        raise HTTPException(status_code=413, detail=f"pdf exceeds max size of {settings.max_pdf_bytes} bytes")

    manifest = job_service.submit_job(
        filename=pdf.filename,
        content=payload,
        content_type=pdf.content_type or "application/pdf",
        title=title,
        author=author,
    )
    return CreateJobResponse(job_id=manifest.job_id, status=manifest.status)


@app.get("/jobs/{job_id}")
async def get_job(job_id: str):
    try:
        return job_service.get_job(job_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f"job not found: {job_id}") from exc


@app.get("/jobs/{job_id}/artifact/{kind}")
async def download_artifact(job_id: str, kind: ArtifactKind) -> Response:
    try:
        manifest = job_service.get_job(job_id)
        content, media_type, filename = storage.download_artifact(manifest, kind)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f"job not found: {job_id}") from exc

    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    return Response(content=content, media_type=media_type, headers=headers)

