from __future__ import annotations

from typing import Any


class DenseRetriever:
    def __init__(self, vector_store: Any) -> None:
        self.vector_store = vector_store

    def search(self, query: str, top_k: int = 50) -> list[dict[str, Any]]:
        return self.vector_store.search_dense(query, top_k=top_k)
