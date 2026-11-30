from __future__ import annotations

from typing import Any


class CitationValidator:
    def validate(self, evidence: list[dict[str, Any]], pdf_page_count: int | None = None) -> dict[str, Any]:
        valid = True
        issues: list[str] = []
        for item in evidence:
            page_start = item.get("page_start")
            page_end = item.get("page_end")
            if pdf_page_count is not None and (page_start is None or page_end is None):
                valid = False
                issues.append("Missing page metadata")
            if pdf_page_count is not None and page_start is not None and page_start > pdf_page_count:
                valid = False
                issues.append(f"Page {page_start} exceeds PDF length")

        return {"valid": valid, "issues": issues}
