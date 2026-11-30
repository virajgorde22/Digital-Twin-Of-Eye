from __future__ import annotations

import re
from typing import Any


class BGEReranker:
    def __init__(self, model_name: str = "BAAI/bge-reranker-v2-m3") -> None:
        self.model_name = model_name
        self.model = None
        self._warned = False

    def rerank(self, question: str, candidate_items: list[dict[str, Any]], top_k: int = 10) -> list[dict[str, Any]]:
        if not candidate_items:
            return []
        reranked: list[dict[str, Any]] = []
        q_terms = set(re.findall(r"[a-zA-Z0-9]+", question.lower()))
        for item in candidate_items:
            chunk = item.get("text") or ""
            chunk_terms = set(re.findall(r"[a-zA-Z0-9]+", chunk.lower()))
            overlap = len(q_terms & chunk_terms)
            score = float(item.get("score", 0.0)) + (overlap * 0.05)
            reranked.append({"chunk_id": item["chunk_id"], "score": score, **item})

        if not self._warned:
            print("Warning: using offline lexical reranking fallback because no local reranker model is available.")
            self._warned = True
        return sorted(reranked, key=lambda row: row["score"], reverse=True)[:top_k]
