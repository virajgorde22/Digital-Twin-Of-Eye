import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PDF_PATH = Path(os.getenv("PDF_PATH", ROOT_DIR / "RAG_PDF.pdf"))
DATA_DIR = ROOT_DIR / "data"
INDEX_DIR = DATA_DIR / "index"
CHUNKS_PATH = DATA_DIR / "chunks.jsonl"
METADATA_PATH = DATA_DIR / "metadata.json"
DEBUG_PATH = DATA_DIR / "debug.json"
EMBEDDING_MODEL = "BAAI/bge-m3"
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", "medical_guideline_v1")
QDRANT_HOST = os.getenv("QDRANT_HOST", "localhost")
QDRANT_PORT = int(os.getenv("QDRANT_PORT", "6333"))
LLM_MODEL = os.getenv("LLM_MODEL", "microsoft/Phi-3-mini-4k-instruct")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
MAX_CANDIDATES = 50
TOP_K = 10

def ensure_directories() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    INDEX_DIR.mkdir(exist_ok=True)
