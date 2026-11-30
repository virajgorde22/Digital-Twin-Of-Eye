from __future__ import annotations

from typing import Any


class AnswerEvaluator:
    def __init__(self) -> None:
        pass

    def faithfulness(self, answer: str, evidence: list[dict[str, Any]]) -> float:
        if not evidence:
            return 0.0
        text = (answer or "").lower()
        evidence_text = " ".join((item.get("text") or "").lower() for item in evidence)
        unsupported_terms = [token for token in ["not in the pdf", "insufficient evidence", "cannot determine"] if token in text]
        if unsupported_terms:
            return 0.9
        if len(text) > 0 and len(evidence_text) > 0:
            overlap = len(set(text.split()) & set(evidence_text.split()))
            return min(1.0, overlap / max(10, len(set(text.split()))))
        return 0.0

    def abstention_accuracy(self, expected_abstain: bool, answer: str) -> float:
        text = (answer or "").lower()
        if expected_abstain:
            return 1.0 if "insufficient evidence" in text or "does not contain sufficient evidence" in text else 0.0
        return 1.0 if "insufficient evidence" not in text else 0.0
