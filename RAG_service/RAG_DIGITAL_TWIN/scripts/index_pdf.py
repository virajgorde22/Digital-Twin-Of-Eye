from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag.rag_pipeline import RAGPipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="Index a PDF into the local RAG vector store.")
    parser.add_argument("--pdf", type=str, default="RAG_PDF.pdf", help="Path to the source PDF.")
    parser.add_argument("--collection", type=str, default="medical_guideline_v1", help="Qdrant collection name.")
    args = parser.parse_args()

    pipeline = RAGPipeline(pdf_path=Path(args.pdf), collection_name=args.collection)
    metadata = pipeline.index_pdf(force_rebuild=True)
    print("Indexed PDF:", metadata)


if __name__ == "__main__":
    main()
