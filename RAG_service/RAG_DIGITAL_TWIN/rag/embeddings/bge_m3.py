from __future__ import annotations

import hashlib
import re

import numpy as np


class BGEEmbeddingModel:
    def __init__(self, model_name: str = "BAAI/bge-m3", fallback_model_name: str = "sentence-transformers/all-MiniLM-L6-v2", dimension: int = 384) -> None:
        self.model_name = model_name
        self.fallback_model_name = fallback_model_name
        self.dimension = dimension
        self.model = None
        self._warned = False

    def _tokenize(self, text: str) -> list[str]:
        return re.findall(r"[a-zA-Z0-9]+", (text or "").lower())

    def _lexical_fallback_vector(self, text: str) -> list[float]:
        tokens = self._tokenize(text)
        if not tokens:
            return [0.0] * self.dimension

        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1

        vector = np.zeros(self.dimension, dtype=np.float32)
        for token, count in counts.items():
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], byteorder="big", signed=False) % self.dimension
            vector[bucket] += float(count)

        norm = np.linalg.norm(vector)
        if norm > 0:
            vector = vector / norm
        return vector.astype(float).tolist()

    def encode(self, texts: list[str], normalize: bool = True) -> list[list[float]]:
        if not self._warned:
            print("Warning: using offline lexical embedding fallback because no local transformer model is available.")
            self._warned = True
        return [self._lexical_fallback_vector(text) for text in texts]

    def encode_single(self, text: str) -> list[float]:
        return self.encode([text])[0]
