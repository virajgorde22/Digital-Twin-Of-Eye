from __future__ import annotations

import json
import re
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

_JUNK_SECTION_NAMES = {
    "general",
    "email",
    "learn more",
    "patient outcome criteria",
    "references",
    "bibliography",
    "table of contents",
    "contents",
    "appendix",
    "index",
}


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

    @staticmethod
    def _is_noisy_chunk(item: dict[str, Any]) -> bool:
        section = str(item.get("section") or "").strip().lower()
        subsection = str(item.get("subsection") or "").strip().lower()
        text = str(item.get("text") or "").strip()
        if not text:
            return True
        if section in _JUNK_SECTION_NAMES or subsection in _JUNK_SECTION_NAMES:
            return True
        if section.startswith("learn more") or subsection.startswith("learn more"):
            return True
        if "references" in section.split() or "bibliography" in section.split():
            return True

        lines = [line.strip() for line in text.splitlines() if line.strip()]
        for line in lines[:2]:
            low = line.lower()
            if low.startswith("section: references") or low.startswith("section: bibliography"):
                return True

        body_lines = [line for line in lines if not line.startswith(("Section:", "Subsection:", "Page:"))]
        body = " ".join(body_lines)
        if len(body) < 60:
            return True
        # Filter Table-of-Contents dot leaders
        if "....." in body or body.count(".") > max(12, len(body) // 10):
            return True
        # Filter web navigation / email contact / resource directory blurbs
        body_lower = body.lower()
        if "http://" in body_lower or "https://" in body_lower or "email:" in body_lower or "@" in body_lower:
            return True
        if body_lower.startswith(("learn more", "find statistics", "patient outcome criteria")):
            return True
        # Filter bibliography/reference list entries (linear-time regex, no nested quantifiers)
        if re.match(r"^\d+\.\s+[A-Z][a-zA-Z\-]*(?:\s+[a-zA-Z\-]+){0,3}\s+[A-Z]{1,4}\b", body[:200]) and (
            "et al" in body or re.search(r"\b(?:19|20)\d{2}\s*[;:]", body)
        ):
            return True
        if body.count("et al.") >= 2 or re.search(r"\b(?:19|20)\d{2};\s*\d+\s*:\s*\d+", body):
            return True
        return False

    @staticmethod
    def _build_treatment_retrieval_query(treatment_context: dict[str, Any]) -> str:
        disease = str(treatment_context.get("disease") or "").strip()
        d_low = disease.lower()
        if d_low in {"hypertension", "hypertensive retinopathy"}:
            return (
                "hypertensive retinopathy systemic hypertension retinal vascular changes "
                "blood pressure eye examination management follow-up warning signs"
            )
        if d_low in {"other diseases", "other", "normal"}:
            return (
                "comprehensive adult medical eye evaluation retinal fundus screening "
                "ophthalmic examination follow-up warning signs"
            )
        if "cataract" in d_low:
            return (
                "cataract diagnosis lens opacity visual impairment cataract surgery "
                "nonsurgical management follow-up warning signs"
            )
        if "glaucoma" in d_low:
            return (
                "glaucoma optic nerve intraocular pressure diagnosis medical therapy "
                "laser trabeculoplasty follow-up monitoring warning signs"
            )
        if "diabetic" in d_low:
            return (
                "diabetic retinopathy screening glycemic blood pressure control "
                "anti-VEGF laser treatment follow-up monitoring warning signs"
            )
        if "macular" in d_low or "amd" in d_low:
            return (
                "age-related macular degeneration AMD dry wet anti-VEGF AREDS "
                "monitoring Amsler grid follow-up warning signs"
            )
        if "myopia" in d_low:
            return (
                "myopia nearsightedness refractive error pathological myopia retinal "
                "examination management follow-up warning signs"
            )
        return (
            f"{disease} retinal eye disease clinical evaluation management "
            "lifestyle follow-up monitoring warning signs"
        )

    @staticmethod
    def _select_focused_chunks(
        chunks: list[dict[str, Any]],
        disease: str,
    ) -> list[dict[str, Any]]:
        d_low = disease.strip().casefold()
        if not d_low or d_low in {"other diseases", "other", "normal"}:
            return []

        if d_low == "hypertension":
            # Avoid intracranial hypertension (IIH) chunks when screening systemic hypertension
            return [
                chunk
                for chunk in chunks
                if not RAGPipeline._is_noisy_chunk(chunk)
                and "intracranial hypertension" not in (chunk.get("text") or "").casefold()
                and any(
                    term in (chunk.get("text") or "").casefold()
                    for term in ("hypertensive", "blood pressure", "retinal vascular", "hypertension")
                )
            ]

        keywords = [d_low]
        if "cataract" in d_low:
            keywords = ["cataract"]
        elif "macular" in d_low or "amd" in d_low:
            keywords = ["macular degeneration", "amd"]
        elif "myopia" in d_low:
            keywords = ["myopia", "myopic"]
        elif "diabetic" in d_low:
            keywords = ["diabetic retinopathy"]
        elif "glaucoma" in d_low:
            keywords = ["glaucoma"]

        return [
            chunk
            for chunk in chunks
            if not RAGPipeline._is_noisy_chunk(chunk)
            and any(
                kw in " ".join((
                    str(chunk.get("section") or ""),
                    str(chunk.get("subsection") or ""),
                    str(chunk.get("text") or "")[:300],
                )).casefold()
                for kw in keywords
            )
        ]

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

        retrieval_query = question
        focused_chunks: list[dict[str, Any]] = []
        if treatment_context:
            retrieval_query = self._build_treatment_retrieval_query(treatment_context)
            disease = str(treatment_context.get("disease") or "").strip()
            focused_chunks = self._select_focused_chunks(filtered_chunks, disease)

        if focused_chunks:
            focused_bm25 = BM25Retriever()
            focused_bm25.build(focused_chunks)
            dense = self.vector_store.search_dense(retrieval_query, top_k=30)
            focused_ids = {c["chunk_id"] for c in focused_chunks}
            dense = [item for item in dense if item["chunk_id"] in focused_ids]
            sparse = focused_bm25.search(retrieval_query, top_k=50)
        else:
            dense = self.vector_store.search_dense(retrieval_query, top_k=60)
            sparse = self.bm25.search(retrieval_query, top_k=60)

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
            if self._is_noisy_chunk(chunk):
                continue
            if treatment_context and str(treatment_context.get("disease") or "").strip().lower() == "hypertension":
                if "intracranial hypertension" in (chunk.get("text") or "").casefold():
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

        reranked = self.reranker.rerank(retrieval_query, candidate_items, top_k=top_k)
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
