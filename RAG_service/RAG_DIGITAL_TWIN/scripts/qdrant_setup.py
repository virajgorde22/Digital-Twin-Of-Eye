from __future__ import annotations

import os
from typing import Any


def ensure_qdrant() -> dict[str, Any]:
    try:
        from qdrant_client import QdrantClient
        host = os.getenv("QDRANT_HOST", "localhost")
        port = int(os.getenv("QDRANT_PORT", "6333"))
        client = QdrantClient(host=host, port=port)
        info = client.get_collections()
        return {"status": "ok", "host": host, "port": port, "collections": info}
    except Exception as exc:  # pragma: no cover
        return {"status": "fallback", "reason": str(exc)}


if __name__ == "__main__":
    print(ensure_qdrant())
