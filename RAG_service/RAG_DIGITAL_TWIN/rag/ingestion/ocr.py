from __future__ import annotations

from typing import Any


def maybe_ocr_page(page: Any, page_number: int) -> str:
    """Return text from OCR if the native extraction is empty.

    In a production environment this may call Tesseract or a cloud OCR service.
    This local prototype marks pages as OCR-based if text is missing and falls back
    to a placeholder message so the pipeline stays traceable.
    """
    fallback = (
        f"[OCR placeholder for page {page_number}: native text extraction was unavailable "
        "and OCR would be required to recover the page content.]"
    )
    return fallback
