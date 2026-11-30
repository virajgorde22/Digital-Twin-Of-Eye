from __future__ import annotations

import re
from typing import Any


def parse_tables_from_page(page_text: str, page_number: int, section: str, subsection: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    line_buffer: list[str] = []
    for line in page_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if "|" in stripped or "\t" in stripped:
            line_buffer.append(stripped)
        elif line_buffer and re.search(r"\d|[A-Z]", stripped):
            # A short title likely belongs to the table block.
            if len(stripped) < 120:
                line_buffer.append(stripped)
    if not line_buffer:
        return rows

    # Heuristic table extraction from text-like tables.
    for block in line_buffer:
        parts = [part.strip() for part in re.split(r"\s*\|\s*|\s*\t\s*", block) if part.strip()]
        if len(parts) >= 2:
            rows.append({
                "table_id": f"table_{page_number}_{len(rows) + 1}",
                "page": page_number,
                "section": section,
                "subsection": subsection,
                "title": "Table from page %s" % page_number,
                "headers": parts[: min(4, len(parts))],
                "rows": [parts],
                "search_text": " ".join(parts),
                "source_method": "native_text",
            })
    return rows
