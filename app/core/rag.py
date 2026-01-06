from pathlib import Path
from typing import List, Tuple, Dict, Any

import chromadb
from chromadb.config import Settings
from openai import OpenAI

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


class EmbeddingProvider:
    def __init__(self) -> None:
        if not settings.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY not configured")
        self.client = OpenAI(
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL,
        )
        self.model = "text-embedding-3-small"
        self.cache: Dict[str, List[float]] = {}

    def embed(self, text: str) -> List[float]:
        if text in self.cache:
            return self.cache[text]
        resp = self.client.embeddings.create(
            model=self.model, input=text.replace("\n", " ")
        )
        emb = resp.data[0].embedding
        self.cache[text] = emb
        return emb


class RAGSystem:
    def __init__(self) -> None:
        self.embedding_provider = EmbeddingProvider()
        path = Path(settings.VECTOR_DB_PATH)
        path.mkdir(parents=True, exist_ok=True)

        self.client = chromadb.PersistentClient(
            path=str(path),
            settings=Settings(allow_reset=True, anonymized_telemetry=False),
        )
        self.collection = self.client.get_or_create_collection(
            name="ecommerce_support",
            metadata={"hnsw:space": "cosine"},
        )

    def build_context(self, query: str, k: int | None = None) -> Tuple[str, List[str]]:
        if k is None:
            k = settings.TOP_K_RETRIEVAL

        q_emb = self.embedding_provider.embed(query)
        res = self.collection.query(query_embeddings=[q_emb], n_results=k)

        parts: List[str] = []
        sources: set[str] = set()

        if res.get("documents"):
            docs = res["documents"][0]
            metas = res["metadatas"][0]
            dists = res["distances"][0]
            for doc, meta, dist in zip(docs, metas, dists):
                score = 1 - (dist / 2)
                if score < settings.SIMILARITY_THRESHOLD:
                    continue
                src = meta.get("source", "unknown")
                sources.add(src)
                parts.append(f"[From {src}]\n{doc}")

        if not parts:
            return "No relevant information found in knowledge base.", []

        return "\n\n".join(parts), list(sources)

    def add_documents(self, documents: Dict[str, str]) -> int:
        ids: List[str] = []
        docs: List[str] = []
        metas: List[Dict[str, Any]] = []

        for source, content in documents.items():
            ids.append(f"{source}-0")
            docs.append(content)
            metas.append({"source": source})
        embs = [self.embedding_provider.embed(d) for d in docs]
        self.collection.upsert(ids=ids, documents=docs, embeddings=embs, metadatas=metas)
        return len(ids)

    def get_stats(self) -> Dict[str, Any]:
        return {
            "total_documents": self.collection.count(),
            "embedding_model": "text-embedding-3-small",
        }

    def clear(self) -> None:
        self.client.reset()
