from __future__ import annotations

from typing import Any


class RetrievalEvaluator:
    def __init__(self) -> None:
        pass

    def recall_at_k(self, relevant_ids: set[str], retrieved_ids: list[str], k: int = 10) -> float:
        if not relevant_ids:
            return 0.0
        top_k = retrieved_ids[:k]
        return len(relevant_ids.intersection(top_k)) / len(relevant_ids)

    def precision_at_k(self, relevant_ids: set[str], retrieved_ids: list[str], k: int = 10) -> float:
        top_k = retrieved_ids[:k]
        if not top_k:
            return 0.0
        return len(relevant_ids.intersection(top_k)) / len(top_k)

    def mrr(self, relevant_ids: set[str], retrieved_ids: list[str]) -> float:
        for idx, item in enumerate(retrieved_ids, start=1):
            if item in relevant_ids:
                return 1.0 / idx
        return 0.0

    def ndcg(self, relevant_ids: set[str], retrieved_ids: list[str], k: int = 10) -> float:
        dcg = 0.0
        for idx, item in enumerate(retrieved_ids[:k], start=1):
            if item in relevant_ids:
                dcg += 1.0 / __import__("math").log2(idx + 1)
        ideal = 0.0
        for idx in range(1, min(len(relevant_ids), k) + 1):
            ideal += 1.0 / __import__("math").log2(idx + 1)
        return dcg / ideal if ideal else 0.0

    def evaluate(self, relevant_ids: set[str], retrieved_ids: list[str]) -> dict[str, float]:
        return {
            "recall@10": self.recall_at_k(relevant_ids, retrieved_ids, 10),
            "precision@10": self.precision_at_k(relevant_ids, retrieved_ids, 10),
            "mrr": self.mrr(relevant_ids, retrieved_ids),
            "ndcg": self.ndcg(relevant_ids, retrieved_ids, 10),
        }
