from __future__ import annotations

import re
from typing import Any

from rank_bm25 import BM25Okapi


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z0-9]+", (text or "").lower())


class BM25Retriever:
    def __init__(self) -> None:
        self.index: BM25Okapi | None = None
        self.documents: list[str] = []
        self.chunk_lookup: dict[str, dict[str, Any]] = {}

    def build(self, chunks: list[dict[str, Any]]) -> None:
        self.documents = []
        self.chunk_lookup = {}
        for chunk in chunks:
            self.documents.append(chunk.get("text", ""))
            self.chunk_lookup[chunk["chunk_id"]] = chunk
        self.index = BM25Okapi([tokenize(doc) for doc in self.documents])

    def search(self, query: str, top_k: int = 50) -> list[dict[str, Any]]:
        if self.index is None:
            return []
        query_tokens = tokenize(query)
        scores = self.index.get_scores(query_tokens)
        ranked = sorted(enumerate(scores), key=lambda item: item[1], reverse=True)[:top_k]
        results: list[dict[str, Any]] = []
        chunk_list = list(self.chunk_lookup.values())
        for idx, score in ranked:
            if idx >= len(chunk_list):
                continue
            chunk = chunk_list[idx]
            results.append({
                "chunk_id": chunk["chunk_id"],
                "score": float(score),
                "text": chunk.get("text", ""),
                "page_start": chunk.get("page_start"),
                "page_end": chunk.get("page_end"),
                "section": chunk.get("section"),
                "subsection": chunk.get("subsection"),
            })
        return results
