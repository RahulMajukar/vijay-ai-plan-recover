from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Iterable

from backend.app.services.document_ingestion_service import DocumentChunk


class LocalEmbeddingProvider:
    """Small deterministic embedding fallback. Replace with Vertex embeddings in production."""

    def embed(self, text: str, dimensions: int = 128) -> list[float]:
        vector = [0.0] * dimensions
        for token in re.findall(r"[a-zA-Z0-9.]+", text.lower()):
            digest = int(hashlib.sha1(token.encode()).hexdigest(), 16)
            vector[digest % dimensions] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]


class RAGService:
    def __init__(self, index_path: Path, vector_store: str = "local"):
        self.index_path = index_path
        self.vector_store = vector_store.lower()
        self.embedding_provider = LocalEmbeddingProvider()
        self.records: list[dict] = []
        self.chroma_collection = None
        if self.vector_store == "chroma":
            self.chroma_collection = self._load_chroma_collection()
        if index_path.exists():
            self.records = json.loads(index_path.read_text(encoding="utf-8"))

    def build_index(self, chunks: Iterable[DocumentChunk]) -> None:
        self.records = []
        for chunk in chunks:
            self.records.append(
                {
                    "chunk_id": chunk.chunk_id,
                    "source": chunk.source,
                    "heading": chunk.heading,
                    "text": chunk.text,
                    "metadata": chunk.metadata,
                    "embedding": self.embedding_provider.embed(chunk.text),
                }
            )
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        self.index_path.write_text(json.dumps(self.records, indent=2), encoding="utf-8")
        if self.chroma_collection is not None:
            self._build_chroma_index()

    def retrieve(self, query: str, top_k: int = 5) -> list[dict[str, str]]:
        if self.chroma_collection is not None:
            chroma_results = self._retrieve_chroma(query, top_k)
            if chroma_results:
                return chroma_results
        if not self.records:
            return []
        query_vector = self.embedding_provider.embed(query)
        scored = []
        for record in self.records:
            score = sum(a * b for a, b in zip(query_vector, record["embedding"]))
            if "8.4" in query and "8.4" in f"{record['heading']} {record['text']}":
                score += 0.25
            scored.append((score, record))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            {
                "source": record["source"],
                "heading": record["heading"],
                "text": record["text"][:1200],
                "score": f"{score:.3f}",
            }
            for score, record in scored[:top_k]
        ]

    def _load_chroma_collection(self):
        try:
            import chromadb

            client = chromadb.PersistentClient(path=str(self.index_path.parent / "chroma"))
            return client.get_or_create_collection("standards")
        except Exception:
            return None

    def _build_chroma_index(self) -> None:
        if self.chroma_collection is None or not self.records:
            return
        ids = [record["chunk_id"] for record in self.records]
        documents = [record["text"] for record in self.records]
        metadatas = [
            {"source": record["source"], "heading": record["heading"], "score_hint": "local"}
            for record in self.records
        ]
        try:
            self.chroma_collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
        except Exception:
            self.chroma_collection = None

    def _retrieve_chroma(self, query: str, top_k: int) -> list[dict[str, str]]:
        if self.chroma_collection is None:
            return []
        try:
            response = self.chroma_collection.query(query_texts=[query], n_results=top_k)
        except Exception:
            return []
        documents = response.get("documents", [[]])[0]
        metadatas = response.get("metadatas", [[]])[0]
        distances = response.get("distances", [[]])[0]
        results: list[dict[str, str]] = []
        for text, metadata, distance in zip(documents, metadatas, distances):
            results.append(
                {
                    "source": metadata.get("source", "unknown"),
                    "heading": metadata.get("heading", "unknown"),
                    "text": text[:1200],
                    "score": f"{1 / (1 + float(distance or 0)):.3f}",
                }
            )
        return results
