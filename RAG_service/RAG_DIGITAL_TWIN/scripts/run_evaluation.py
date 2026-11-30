from __future__ import annotations

from rag.evaluation.dataset import EvaluationDataset


def main() -> None:
    dataset = EvaluationDataset()
    print(dataset.as_list())


if __name__ == "__main__":
    main()
