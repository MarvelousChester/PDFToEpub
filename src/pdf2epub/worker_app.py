from __future__ import annotations

from fastapi import FastAPI

from pdf2epub.jobs import JobService
from pdf2epub.models import WorkerTaskPayload
from pdf2epub.settings import get_settings


settings = get_settings()
job_service = JobService(settings)
app = FastAPI(title="PDF to EPUB Worker", version="0.1.0")


@app.get("/healthz")
async def healthcheck() -> dict[str, str]:
    return {"status": "ok", "component": "worker"}


@app.post("/tasks/convert")
async def convert_task(payload: WorkerTaskPayload) -> dict[str, str]:
    manifest = job_service.process_job(payload.job_id)
    return {"job_id": manifest.job_id, "status": manifest.status.value}

