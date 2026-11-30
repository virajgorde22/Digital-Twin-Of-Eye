from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag.rag_pipeline import RAGPipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Query the local medical guideline RAG system.")
    parser.add_argument("--pdf", type=str, default="RAG_PDF.pdf", help="Path to the source PDF.")
    parser.add_argument("--question", type=str, required=True, help="Question to answer.")
    parser.add_argument("--debug", action="store_true", help="Show detailed debug output.")
    parser.add_argument("--top-k", type=int, default=8, help="Number of reranked context chunks to pass to the answer layer.")
    args = parser.parse_args()

    pipeline = RAGPipeline(pdf_path=Path(args.pdf), collection_name="medical_guideline_v1")
    result = pipeline.query(args.question, debug=args.debug, top_k=args.top_k)
    print(json.dumps({"answer": result["answer"], "verdict": result["verdict"], "reranked": result["reranked"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
