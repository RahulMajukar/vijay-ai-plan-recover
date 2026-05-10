from pathlib import Path

from backend.app.services.document_ingestion_service import DocumentIngestionService
from backend.app.services.rag_service import RAGService


class StandardsRetrievalAgent:
    name = "standards_retrieval_agent"

    def __init__(self, rag_service: RAGService, ingestion_service: DocumentIngestionService):
        self.rag_service = rag_service
        self.ingestion_service = ingestion_service

    def ingest(self, standards_dir: Path) -> int:
        chunks = self.ingestion_service.ingest_folder(standards_dir, self.rag_service.index_path.with_suffix(".chunks.json"))
        self.rag_service.build_index(chunks)
        return len(chunks)

    def retrieve_required_context(self) -> list[dict[str, str]]:
        queries = [
            "ISO 22301 8.4.1 business continuity plans procedures documented information activation warning communication roles",
            "ISO 22301 8.4.2 response structure roles responsibilities warning communication",
            "DRI Professional Practices program management risk assessment BIA strategy incident response plan development exercise crisis communications external coordination",
        ]
        context: list[dict[str, str]] = []
        seen = set()
        for query in queries:
            for item in self.rag_service.retrieve(query, top_k=4):
                key = (item["source"], item["heading"])
                if key not in seen:
                    context.append(item)
                    seen.add(key)
        return context
