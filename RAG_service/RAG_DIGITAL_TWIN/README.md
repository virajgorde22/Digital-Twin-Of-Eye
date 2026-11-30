# Clinical Guideline RAG

This project implements a structure-aware retrieval augmented generation pipeline for a long medical PDF. The system is designed to preserve the source document hierarchy, store page-aware metadata, use hybrid retrieval, rerank results, and answer only from the retrieved PDF evidence.

## Features

- Structure-aware PDF ingestion and page metadata preservation
- Semantic chunking that keeps headings and related content together
- Dense retrieval using BAAI/bge-m3
- Sparse retrieval using BM25
- Reciprocal-rank hybrid combination and reranking with BAAI/bge-reranker-v2-m3
- Evidence-grounded answer generation with explicit insufficiency handling
- Citation metadata validation and debug logging
- Local Qdrant-backed indexing with an in-memory fallback

## Project layout

- rag/ingestion/
- rag/chunking/
- rag/embeddings/
- rag/retrieval/
- rag/generation/
- rag/evaluation/
- rag/storage/
- scripts/

## Environment

1. Create a virtual environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Copy the example environment file:

```bash
copy .env.example .env
```

## Index the PDF

```bash
python scripts/index_pdf.py --pdf RAG_PDF.pdf
```

## Query the RAG system

```bash
python scripts/query_rag.py --question "What are the recommended follow-up intervals?" --debug
```

## FastAPI backend

```bash
uvicorn rag.app.main:app --reload --host 127.0.0.1 --port 8001
```

The API documentation is available at `http://127.0.0.1:8001/docs`. Check
service status at `/health` and send questions to `/query`:

```json
{
	"question": "Are there follow-up intervals stated for the treatment pathway?",
	"top_k": 8
}
```

Answers are returned as detailed numbered points with evidence citations. The `image` field is `null` until an image-generation service is configured.

Spring Boot uses `POST /rag/generate` to request an evidence-grounded treatment
plan. The request is built server-side from the saved prediction and the
authenticated patient's relevant health-profile fields; the browser cannot
submit clinical context or override the server prompt. The service returns
`disease`, `diseaseExplanation`, `treatmentPlan`, `lifestyle`, `followUp`,
`warningSigns`, `sources`, and `disclaimer`. Start this service on port 8001
because the existing prediction service uses port 8000.

Treatment-plan generation requires an OpenAI-compatible chat completion service.
Copy `.env.example` to `.env`, add your provider's API key, and restart FastAPI:

```env
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=your_api_key
```

Without an LLM configuration, `/query` can still return retrieved evidence,
but `/rag/generate` responds with HTTP 503 rather than presenting missing
generation as a lack of medical evidence. Keep `.env` private and do not commit
it.

After changing the PDF or chunking logic, rebuild the index before restarting
the service:

```bash
python scripts/index_pdf.py --pdf RAG_PDF.pdf
```

Treatment retrieval first prioritizes chunks whose section or subsection names
the predicted disease, then ranks those passages for the requested clinical
topics. This prevents unrelated high-scoring chunks from dominating the plan.

## Notes

- This is designed to be a production-friendly local prototype.
- If no Qdrant service is available, the code falls back to a local in-memory vector store.
- The system should abstain when the retrieved evidence is insufficient.
