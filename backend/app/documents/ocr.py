"""Text recognition (OCR) for scanned PDF pages, fully on this computer.

RapidOCR ships its models inside the package, so nothing is downloaded. The engine is
loaded on first use (it takes a moment) and then reused.
"""

import threading
from typing import Any

_engine: Any = None
_lock = threading.Lock()

RENDER_SCALE = 2  # 144 dpi: sharp enough for normal resume fonts, still fast


class OcrUnavailable(Exception):
    """The OCR libraries aren't installed or can't run on this computer."""


def _get_engine() -> Any:
    global _engine
    with _lock:
        if _engine is None:
            try:
                from rapidocr import RapidOCR
            except ImportError as exc:  # e.g. no onnxruntime build for this computer
                raise OcrUnavailable("Text recognition isn't available on this computer") from exc
            # "error" log level: RapidOCR logs nothing during normal use.
            _engine = RapidOCR(params={"Global.log_level": "error"})
        return _engine


def ocr_available() -> bool:
    try:
        _get_engine()
    except OcrUnavailable:
        return False
    return True


def read_page(page: Any) -> str:
    """Recognise the text on one PDF page (a pypdfium2 page). Returns "" if none found."""
    engine = _get_engine()
    bitmap = page.render(scale=RENDER_SCALE)
    try:
        result = engine(bitmap.to_pil())
    finally:
        bitmap.close()
    lines = result.txts or ()
    return "\n".join(line.strip() for line in lines if line.strip())
