from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import CHUNKS_PATH, DEFAULT_PDF_PATH, DEBUG_PATH, ensure_directories
from .storage.qdrant import QdrantVectorStore
from .ingestion.pdf_parser import extract_document_objects
from .chunking.semantic_chunker import SemanticChunker
from .embeddings.bge_m3 import BGEEmbeddingModel
from .retrieval.bm25 import BM25Retriever
from .retrieval.hybrid import HybridRetriever
from .retrieval.reranker import BGEReranker
from .generation.answer import AnswerGenerator
from .generation.citation_validator import CitationValidator
from .utils import setup_logging

logger = setup_logging("rag.pipeline")


class RAGPipeline:
    def __init__(self, pdf_path: str | Path = DEFAULT_PDF_PATH, collection_name: str = "medical_guideline_v1") -> None:
        ensure_directories()
        self.pdf_path = Path(pdf_path)
        self.collection_name = collection_name
        self.embedding_model = BGEEmbeddingModel()
        self.vector_store = QdrantVectorStore(collection_name=collection_name, embedding_model=self.embedding_model)
        self.bm25 = BM25Retriever()
        self.hybrid = HybridRetriever()
        self.reranker = BGEReranker()
        self.answer_generator = AnswerGenerator()
        self.citation_validator = CitationValidator()
        self._load_existing_chunks()

    def _load_existing_chunks(self) -> None:
        if not CHUNKS_PATH.is_file():
            return

        with CHUNKS_PATH.open("r", encoding="utf-8") as handle:
            chunks = [json.loads(line) for line in handle if line.strip()]

        if chunks:
            self.vector_store.add_documents(chunks)
            self.bm25.build(chunks)

    def index_pdf(self, force_rebuild: bool = False) -> dict[str, Any]:
        logger.info("Indexing PDF: %s", self.pdf_path)

        chunks = SemanticChunker().chunk_document(self.pdf_path)
        if not chunks:
            raise ValueError(f"No chunks created from PDF: {self.pdf_path}")

        self.vector_store.clear_collection()
        self.vector_store.add_documents(chunks)
        self.bm25.build(chunks)

        metadata = {"document_id": self.pdf_path.stem, "pdf_path": str(self.pdf_path), "chunk_count": len(chunks)}
        with open(CHUNKS_PATH, "w", encoding="utf-8") as handle:
            for chunk in chunks:
                handle.write(json.dumps(chunk, ensure_ascii=False) + "\n")

        return metadata

    def query(
        self,
        question: str,
        debug: bool = False,
        top_k: int = 10,
        filters: dict | None = None,
        treatment_context: dict[str, Any] | None = None,
    ):
        doc_chunks = self.vector_store.list_chunks()
        if not doc_chunks:
            raise ValueError("No indexed chunks available. Run the index step first.")

        filtered_chunks = doc_chunks
        if filters:
            filtered_chunks = []
            for chunk in doc_chunks:
                if filters.get("section") and chunk.get("section") != filters["section"]:
                    continue
                if filters.get("subsection") and chunk.get("subsection") != filters["subsection"]:
                    continue
                if filters.get("chunk_type") and chunk.get("chunk_type") != filters["chunk_type"]:
                    continue
                filtered_chunks.append(chunk)

        focused_chunks = []
        if treatment_context:
            disease = str(treatment_context.get("disease") or "").strip().casefold()
            if disease:
                focused_chunks = [
                    chunk
                    for chunk in filtered_chunks
                    if disease in " ".join((
                        str(chunk.get("section") or ""),
                        str(chunk.get("subsection") or ""),
                    )).casefold()
                ]

        if focused_chunks:
            focused_bm25 = BM25Retriever()
            focused_bm25.build(focused_chunks)
            dense = []
            sparse = focused_bm25.search(question, top_k=50)
        else:
            dense = self.vector_store.search_dense(question, top_k=50)
            sparse = self.bm25.search(question, top_k=50)
        hybrid = self.hybrid.combine(dense, sparse)

        candidate_items = []
        seen = set()
        for item in hybrid:
            chunk_id = item["chunk_id"]
            if chunk_id in seen:
                continue
            seen.add(chunk_id)
            chunk = self.vector_store.get_chunk(chunk_id) or {}
            if filters:
                section_match = filters.get("section") and chunk.get("section") == filters["section"]
                if filters.get("section") and not section_match:
                    continue
            candidate_items.append({
                "chunk_id": chunk_id,
                "score": float(item.get("score", 0.0)),
                "text": chunk.get("text", item.get("text", "")),
                "section": chunk.get("section"),
                "subsection": chunk.get("subsection"),
                "page_start": chunk.get("page_start"),
                "page_end": chunk.get("page_end"),
            })
        reranked = self.reranker.rerank(question, candidate_items, top_k=top_k)
        selected = reranked[:top_k]

        final_context = []
        for item in selected:
            chunk = self.vector_store.get_chunk(item["chunk_id"])
            if chunk:
                final_context.append(chunk)

        treatment_guidance = None
        if treatment_context is None:
            verdict, answer = self.answer_generator.answer(question, final_context)
        else:
            treatment_guidance = self.answer_generator.treatment_plan(
                treatment_context,
                final_context,
            )
            verdict = "SUPPORTED" if final_context else "NOT_SUPPORTED"
            answer = json.dumps(treatment_guidance, ensure_ascii=False)
        citation_check = self.citation_validator.validate(final_context, pdf_page_count=None)
        payload = {
            "question": question,
            "dense": dense[:10],
            "sparse": sparse[:10],
            "hybrid": hybrid[:10],
            "reranked": reranked[:10],
            "final_context": final_context,
            "answer": answer,
            "verdict": verdict,
            "citation_check": citation_check,
        }
        if treatment_guidance is not None:
            payload["treatment_guidance"] = treatment_guidance

        if debug:
            with open(DEBUG_PATH, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)

        return payload
