from __future__ import annotations

import json

from google.cloud import tasks_v2

from pdf2epub.models import WorkerTaskPayload
from pdf2epub.settings import Settings


class TaskQueue:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = tasks_v2.CloudTasksClient()

    def enqueue_conversion(self, job_id: str) -> str:
        payload = WorkerTaskPayload(job_id=job_id).model_dump_json().encode("utf-8")
        task = tasks_v2.Task(
            http_request=tasks_v2.HttpRequest(
                http_method=tasks_v2.HttpMethod.POST,
                url=f"{self._settings.worker_url.rstrip('/')}/tasks/convert",
                headers={"Content-Type": "application/json"},
                body=payload,
                oidc_token=tasks_v2.OidcToken(
                    service_account_email=self._settings.tasks_invoker_service_account,
                    audience=self._settings.worker_url,
                ),
            )
        )
        created = self._client.create_task(
            tasks_v2.CreateTaskRequest(
                parent=self._client.queue_path(
                    self._settings.google_cloud_project,
                    self._settings.region,
                    self._settings.queue_name,
                ),
                task=task,
            )
        )
        return created.name

