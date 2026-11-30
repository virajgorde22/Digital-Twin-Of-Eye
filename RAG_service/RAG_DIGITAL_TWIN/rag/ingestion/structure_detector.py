from __future__ import annotations

import re


def is_heading(line: str) -> bool:
    text = line.strip()
    if not text:
        return False
    if len(text) > 90:
        return False
    if text.isupper() and len(text) < 80:
        return True
    if re.match(r"^(?:[IVXLC]+\.?\s+)?[A-Z][A-Za-z0-9,\-\s/()]{1,80}$", text):
        return True
    if re.match(r"^\d+(?:[\.-]\d+)*\s+[A-Z]", text):
        return True
    if re.match(r"^[A-Z][A-Za-z0-9\- ]{2,80}$", text):
        return True
    return False


def detect_hierarchy(page_text: str) -> tuple[str, str]:
    headings: list[str] = []
    for line in page_text.splitlines():
        clean = line.strip()
        if is_heading(clean):
            headings.append(clean)
    section = headings[0] if headings else "General"
    subsection = headings[1] if len(headings) > 1 else section
    return section, subsection
