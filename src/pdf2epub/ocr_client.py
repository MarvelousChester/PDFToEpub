from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


_MODULE_PATH = Path(__file__).with_name("ZLM-OCR.py")
_SPEC = spec_from_file_location("pdf2epub._glm_ocr_impl", _MODULE_PATH)
if _SPEC is None or _SPEC.loader is None:  # pragma: no cover - defensive import guard.
    raise ImportError(f"Could not load OCR implementation from {_MODULE_PATH}")

_MODULE = module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)

OcrClient = _MODULE.OcrClient
ZlmOcrClient = _MODULE.ZlmOcrClient
Settings = _MODULE.Settings
base64 = _MODULE.base64
fitz = _MODULE.fitz
httpx = _MODULE.httpx
