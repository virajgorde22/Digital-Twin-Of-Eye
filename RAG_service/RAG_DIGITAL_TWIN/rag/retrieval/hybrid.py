from __future__ import annotations

from typing import Any


class HybridRetriever:
    def combine(self, dense: list[dict[str, Any]], sparse: list[dict[str, Any]], alpha: float = 0.7, beta: float = 0.3) -> list[dict[str, Any]]:
        fused: dict[str, dict[str, Any]] = {}

        for rank, item in enumerate(dense):
            chunk_id = item["chunk_id"]
            fused.setdefault(chunk_id, {"chunk_id": chunk_id, "score": 0.0, "dense": 0.0, "sparse": 0.0})
            fused[chunk_id]["dense"] = float(item.get("score", 0.0))
            fused[chunk_id]["score"] += float(item.get("score", 0.0)) * alpha / (60 + rank)

        for rank, item in enumerate(sparse):
            chunk_id = item["chunk_id"]
            fused.setdefault(chunk_id, {"chunk_id": chunk_id, "score": 0.0, "dense": 0.0, "sparse": 0.0})
            fused[chunk_id]["sparse"] = float(item.get("score", 0.0))
            fused[chunk_id]["score"] += float(item.get("score", 0.0)) * beta / (60 + rank)

        items = sorted(fused.values(), key=lambda row: row["score"], reverse=True)
        return items
