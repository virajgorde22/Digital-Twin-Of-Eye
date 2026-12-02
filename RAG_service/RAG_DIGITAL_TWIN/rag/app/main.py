from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from rag.config import CHUNKS_PATH
from rag.generation.answer import TreatmentPlanGenerationError
from rag.rag_pipeline import RAGPipeline

app = FastAPI(title="Medical Guideline RAG API", version="1.0.0")


class QueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    top_k: int = Field(default=8, ge=1, le=20)
    debug: bool = False


class Citation(BaseModel):
    chunk_id: str
    section: str | None = None
    subsection: str | None = None
    page_start: int | None = None
    page_end: int | None = None


class QueryResponse(BaseModel):
    question: str
    answer: str
    verdict: str
    citations: list[Citation]
    image: dict[str, Any] | None = None


class TreatmentPlanRequest(BaseModel):
    predictionId: int = Field(gt=0)
    disease: str = Field(min_length=1, max_length=200)
    confidence: float | None = None
    eyeSide: str = Field(min_length=1, max_length=20)
    age: int | None = Field(default=None, ge=0, le=130)
    gender: str | None = Field(default=None, max_length=40)
    diabetes: bool | None = None
    hypertension: bool | None = None
    highCholesterol: bool | None = None
    familyHistory: bool | None = None
    previousEyeDisease: str | None = Field(default=None, max_length=500)
    previousEyeTreatment: str | None = Field(default=None, max_length=500)
    currentMedication: str | None = Field(default=None, max_length=500)
    additionalInformation: str | None = Field(default=None, max_length=1000)


class TreatmentPlanResponse(BaseModel):
    disease: str
    diseaseExplanation: str
    treatmentPlan: list[str]
    lifestyle: list[str]
    followUp: str
    warningSigns: list[str]
    sources: list[str]
    disclaimer: str


@lru_cache(maxsize=1)
def get_pipeline() -> RAGPipeline:
    return RAGPipeline()


@app.get("/health")
def health() -> dict[str, int | str]:
    indexed_chunks = 0
    if CHUNKS_PATH.is_file():
        with CHUNKS_PATH.open("r", encoding="utf-8") as handle:
            indexed_chunks = sum(1 for line in handle if line.strip())
    return {"status": "ok", "indexed_chunks": indexed_chunks}


@app.post("/query", response_model=QueryResponse)
def query(request: QueryRequest) -> QueryResponse:
    try:
        result = get_pipeline().query(
            request.question,
            debug=request.debug,
            top_k=request.top_k,
        )
    except ValueError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    citations = [
        Citation(
            chunk_id=item["chunk_id"],
            section=item.get("section"),
            subsection=item.get("subsection"),
            page_start=item.get("page_start"),
            page_end=item.get("page_end"),
        )
        for item in result["final_context"]
    ]
    return QueryResponse(
        question=result["question"],
        answer=result["answer"],
        verdict=result["verdict"],
        citations=citations,
        image=None,
    )


@app.post("/rag/generate", response_model=TreatmentPlanResponse)
def generate_treatment_plan(
    request: TreatmentPlanRequest,
) -> TreatmentPlanResponse:
    context = request.model_dump(exclude={"predictionId"})
    question = (
        f"For {request.disease}, what does the guideline say about disease "
        "progression, diagnosis, treatment options, and follow-up monitoring?"
    )
    try:
        result = get_pipeline().query(
            question,
            top_k=8,
            treatment_context=context,
        )
    except ValueError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except TreatmentPlanGenerationError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    guidance = result["treatment_guidance"]
    sources = _format_clean_sources(result["final_context"])
    return TreatmentPlanResponse(
        disease=request.disease,
        diseaseExplanation=guidance["diseaseExplanation"],
        treatmentPlan=guidance["treatmentPlan"],
        lifestyle=guidance["lifestyle"],
        followUp=guidance["followUp"],
        warningSigns=guidance["warningSigns"],
        sources=sources,
        disclaimer=(
            "This is AI-generated clinical decision support based on retrieved "
            "guideline evidence, not a diagnosis or prescription. A qualified "
            "ophthalmologist must make final diagnosis and treatment decisions."
        ),
    )


_EXCLUDED_SOURCE_TITLES = {
    "general",
    "email",
    "learn more",
    "patient outcome criteria",
    "retrieved medical guideline",
    "references",
    "bibliography",
    "table of contents",
    "contents",
    "history",
    "examination",
    "diagnosis",
    "other tests",
}


def _format_clean_sources(final_context: list[dict[str, Any]]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in final_context:
        for candidate in (item.get("section"), item.get("subsection")):
            title = re.sub(r"\s+", " ", str(candidate or "")).strip(" .:-•")
            if not title or len(title) < 6 or len(title) > 90:
                continue
            low = title.lower()
            if low in _EXCLUDED_SOURCE_TITLES:
                continue
            if re.match(r"^p\d+$", low) or re.match(r"^\d+\.\s", title) or "http" in low or "@" in low:
                continue
            if low.startswith(("learn more", "find statistics", "use ", "it is ", "at the ", "when ")):
                continue
            if low.endswith((" for", " of", " the", " and", " to", " in", " with")):
                continue
            if low in seen:
                continue
            seen.add(low)
            cleaned.append(title)
            break
        if len(cleaned) >= 4:
            break
    return cleaned
