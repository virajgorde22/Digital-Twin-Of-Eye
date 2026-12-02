from __future__ import annotations

from typing import Any

from ..config import COLLECTION_NAME, QDRANT_HOST, QDRANT_PORT
from ..embeddings.bge_m3 import BGEEmbeddingModel


class QdrantVectorStore:
    def __init__(self, collection_name: str = COLLECTION_NAME, embedding_model: BGEEmbeddingModel | None = None) -> None:
        self.collection_name = collection_name
        self.embedding_model = embedding_model or BGEEmbeddingModel()
        self._chunks: dict[str, dict[str, Any]] = {}
        self._dense_lookup: dict[str, list[float]] = {}
        self._collection = []

    def clear_collection(self) -> None:
        self._chunks.clear()
        self._dense_lookup.clear()
        self._collection.clear()

    def add_documents(self, chunks: list[dict[str, Any]]) -> None:
        for chunk in chunks:
            chunk_id = chunk["chunk_id"]
            if chunk_id in self._chunks:
                continue
            text = chunk.get("text", "")
            embed = self.embedding_model.encode_single(text)
            self._chunks[chunk_id] = chunk
            self._dense_lookup[chunk_id] = embed
            self._collection.append({"chunk_id": chunk_id, "embedding": embed, "chunk": chunk})

    def list_chunks(self) -> list[dict[str, Any]]:
        return list(self._chunks.values())

    def get_chunk(self, chunk_id: str) -> dict[str, Any] | None:
        return self._chunks.get(chunk_id)

    def search_dense(self, query: str, top_k: int = 50) -> list[dict[str, Any]]:
        if not self._collection:
            return []
        query_vector = self.embedding_model.encode_single(query)
        results: list[dict[str, Any]] = []
        for entry in self._collection:
            chunk = entry["chunk"]
            embedding = entry["embedding"]
            score = sum(a * b for a, b in zip(query_vector, embedding))
            results.append({"chunk_id": chunk["chunk_id"], "score": float(score), "text": chunk.get("text")})
        return sorted(results, key=lambda row: row["score"], reverse=True)[:top_k]

    def __len__(self) -> int:
        return len(self._collection)
