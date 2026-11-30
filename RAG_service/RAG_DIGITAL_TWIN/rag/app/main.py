from __future__ import annotations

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
    sources = []
    for item in result["final_context"]:
        source = item.get("section") or "Retrieved medical guideline"
        page_start = item.get("page_start")
        page_end = item.get("page_end")
        if page_start is not None:
            page_label = (
                str(page_start)
                if page_end is None or page_end == page_start
                else f"{page_start}-{page_end}"
            )
            source += f" (PDF p. {page_label})"
        sources.append(source)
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
