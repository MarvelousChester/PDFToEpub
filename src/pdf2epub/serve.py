from __future__ import annotations

from pdf2epub.api_app import app as api_app
from pdf2epub.settings import get_settings
from pdf2epub.worker_app import app as worker_app


settings = get_settings()
app = worker_app if settings.app_component == "worker" else api_app

