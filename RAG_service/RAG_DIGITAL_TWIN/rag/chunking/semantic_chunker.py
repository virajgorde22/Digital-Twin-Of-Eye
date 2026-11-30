from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from ..ingestion.pdf_parser import extract_document_objects, extract_tables
from ..utils import normalize_whitespace


class SemanticChunker:
    def __init__(self, target_tokens: int = 700, overlap_tokens: int = 120) -> None:
        if target_tokens < 1:
            raise ValueError("target_tokens must be greater than zero")
        if overlap_tokens < 0 or overlap_tokens >= target_tokens:
            raise ValueError("overlap_tokens must be between zero and target_tokens")
        self.target_tokens = target_tokens
        self.overlap_tokens = overlap_tokens

    def _chunk_text(
        self,
        items: list[dict[str, Any]],
        heading: str,
        section: str,
        subsection: str,
        document_id: str,
    ) -> list[dict[str, Any]]:
        words = [
            (word, item["page"])
            for item in items
            for word in normalize_whitespace(item["text"]).split()
        ]
        if not words:
            return []

        chunks = []
        start = 0
        while start < len(words):
            end = min(start + self.target_tokens, len(words))
            chunk_words = words[start:end]
            clean_text = " ".join(word for word, _ in chunk_words)
            page_start = chunk_words[0][1]
            page_end = chunk_words[-1][1]
            chunk_id = hashlib.sha1(
                f"{document_id}:{section}:{subsection}:{page_start}:{clean_text[:200]}".encode("utf-8")
            ).hexdigest()[:16]
            chunks.append({
                "chunk_id": chunk_id,
                "document_id": document_id,
                "page_start": page_start,
                "page_end": page_end,
                "section": section,
                "subsection": subsection,
                "chunk_type": "text",
                "text": f"Section: {heading}\n\n{clean_text}",
                "previous_chunk_id": None,
                "next_chunk_id": None,
            })
            if end == len(words):
                break
            start = end - self.overlap_tokens

        return chunks

    def chunk_document(self, pdf_path: str | Path) -> list[dict[str, Any]]:
        objects = extract_document_objects(pdf_path)
        tables = extract_tables(pdf_path)
        document_id = Path(pdf_path).stem

        grouped: list[tuple[tuple[str, str], list[dict[str, Any]]]] = []
        current_key: tuple[str, str] | None = None
        current_items: list[dict[str, Any]] = []
        for obj in objects:
            if obj.content_type in {"heading", "paragraph", "figure", "reference"}:
                key = (obj.section, obj.subsection)
                if current_key is not None and key != current_key:
                    grouped.append((current_key, current_items))
                    current_items = []
                current_key = key
                current_items.append({
                    "page": obj.page,
                    "text": obj.text,
                    "content_type": obj.content_type,
                    "source_method": obj.source_method,
                })
        if current_key is not None:
            grouped.append((current_key, current_items))

        chunks: list[dict[str, Any]] = []
        for (section, subsection), items in grouped:
            heading = subsection if subsection else section
            chunks.extend(
                self._chunk_text(items, heading, section, subsection, document_id)
            )

        for table in tables:
            table_chunk = {
                "chunk_id": hashlib.sha1(f"{document_id}:table:{table['table_id']}".encode("utf-8")).hexdigest()[:16],
                "document_id": document_id,
                "page_start": table["page"],
                "page_end": table["page"],
                "section": table.get("section", "General"),
                "subsection": table.get("subsection", "General"),
                "chunk_type": "table",
                "text": f"Section: {table.get('section', 'General')}\n\n{table.get('search_text', '')}",
                "table_id": table["table_id"],
                "previous_chunk_id": None,
                "next_chunk_id": None,
            }
            chunks.append(table_chunk)

        for index in range(len(chunks)):
            if index > 0:
                chunks[index]["previous_chunk_id"] = chunks[index - 1]["chunk_id"]
            if index < len(chunks) - 1:
                chunks[index]["next_chunk_id"] = chunks[index + 1]["chunk_id"]

        return chunks
