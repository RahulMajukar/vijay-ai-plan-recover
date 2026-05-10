from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from backend.app.agents.bia_scoring_agent import BIAScoringAgent
from backend.app.agents.evidence_report_agent import EvidenceReportAgent
from backend.app.agents.intake_agent import IntakeAgent
from backend.app.agents.risk_registry_agent import RiskRegistryAgent
from backend.app.agents.standards_retrieval_agent import StandardsRetrievalAgent
from backend.app.agents.underwriting_agent import UnderwritingAgent
from backend.app.agents.validation_agent import ValidationAgent
from backend.app.config import Settings
from backend.app.data_access.local_repository import LocalRepository
from backend.app.schemas.report import ReportArtifact
from backend.app.schemas.scoring import AssessmentResult
from backend.app.services.document_ingestion_service import DocumentIngestionService
from backend.app.services.graphrag_service import GraphRAGService
from backend.app.services.llm_service import LLMService
from backend.app.services.rag_service import RAGService
from backend.app.services.report_generation_service import ReportGenerationService
from backend.app.services.scoring_service import ScoringService


class OrchestratorAgent:
    """ADK-shaped orchestrator.

    google-adk can wrap this class as a tool/agent in production. The MVP keeps
    the orchestration import-free so it runs locally without cloud credentials.
    """

    name = "orchestrator_agent"

    def __init__(self, settings: Settings, repository: LocalRepository):
        self.settings = settings
        self.repository = repository
        rag = RAGService(settings.storage_path / "rag" / "standards_index.json", settings.vector_store)
        ingestion = DocumentIngestionService()
        self.intake_agent = IntakeAgent()
        self.standards_agent = StandardsRetrievalAgent(rag, ingestion)
        self.scoring_agent = BIAScoringAgent(ScoringService())
        self.risk_agent = RiskRegistryAgent()
        self.underwriting_agent = UnderwritingAgent(LLMService(settings))
        self.validation_agent = ValidationAgent()
        self.report_agent = EvidenceReportAgent(ReportGenerationService())
        self.graph_service = GraphRAGService()

    def run(
        self,
        essentials_json: Path,
        bcp_xlsx: Path | None,
        standards_dir: Path,
        report_template: Path | None,
        company_id: str | None = None,
        assessment_id: str | None = None,
    ) -> tuple[AssessmentResult, ReportArtifact, list[str]]:
        assessment_id = assessment_id or uuid4().hex
        intake = self.intake_agent.parse(essentials_json, company_id or "company", assessment_id)
        chunks = self.standards_agent.ingest(standards_dir) if standards_dir.exists() else 0
        standards_context = self.standards_agent.retrieve_required_context() if chunks else []
        result = self.scoring_agent.run(intake, bcp_xlsx)
        result.risk_registry = self.risk_agent.run(result)
        result.underwriting_summary = self.underwriting_agent.run(result)
        validation_issues = self.validation_agent.run(intake, result, standards_context)
        if validation_issues:
            result.top_gaps = list(dict.fromkeys(result.top_gaps + validation_issues))
        output_dir = self.settings.storage_path / "tenants" / intake.company_id / "assessments" / assessment_id / "reports"
        artifacts = self.report_agent.run(intake, result, output_dir, report_template)
        graph_path = output_dir.parent / "graphrag.json"
        self.graph_service.build_graph(intake, result, graph_path, standards_context)
        payload = {
            "intake": intake.model_dump(),
            "result": result.model_dump(),
            "artifacts": artifacts.model_dump(),
            "standards_context": standards_context,
            "graph_path": str(graph_path),
        }
        self.repository.save_assessment(assessment_id, intake.company_id, intake.profile.company_name, payload)
        return result, artifacts, validation_issues
