from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class EvalQuestion:
    question: str
    expected_section: str | None = None
    expected_answer_type: str = "factual"
    needs_multi_hop: bool = False
    answer_in_table: bool = False
    should_abstain: bool = False


class EvaluationDataset:
    def __init__(self) -> None:
        self.questions: list[EvalQuestion] = [
            EvalQuestion("What does the document state about follow-up in the management section?", "Management", "factual"),
            EvalQuestion("Where are the major recommendations for diagnosis located?", "Diagnosis", "section"),
            EvalQuestion("What does the table describe for intervention thresholds?", expected_answer_type="table", answer_in_table=True),
            EvalQuestion("What information is not present in this PDF?", should_abstain=True),
        ]

    def as_list(self) -> list[dict[str, Any]]:
        return [
            {"question": item.question, "expected_section": item.expected_section, "answer_type": item.expected_answer_type, "needs_multi_hop": item.needs_multi_hop, "answer_in_table": item.answer_in_table, "should_abstain": item.should_abstain}
            for item in self.questions
        ]
