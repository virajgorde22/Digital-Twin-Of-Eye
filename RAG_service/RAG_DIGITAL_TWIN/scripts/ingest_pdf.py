from __future__ import annotations

import argparse
from pathlib import Path

from rag.chunking.semantic_chunker import SemanticChunker
from rag.ingestion.pdf_parser import extract_document_objects, extract_tables


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest a PDF and export structured document objects and chunks.")
    parser.add_argument("--pdf", type=str, default="RAG_PDF.pdf")
    args = parser.parse_args()

    pdf_path = Path(args.pdf)
    objects = extract_document_objects(pdf_path)
    tables = extract_tables(pdf_path)
    chunks = SemanticChunker().chunk_document(pdf_path)

    print({
        "document_objects": len(objects),
        "tables": len(tables),
        "chunks": len(chunks),
        "sample_chunk": chunks[0] if chunks else None,
    })


if __name__ == "__main__":
    main()
