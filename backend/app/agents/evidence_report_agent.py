from pathlib import Path

from backend.app.schemas.intake import IntakeData
from backend.app.schemas.report import ReportArtifact
from backend.app.schemas.scoring import AssessmentResult
from backend.app.services.report_generation_service import ReportGenerationService


class EvidenceReportAgent:
    name = "evidence_report_agent"

    def __init__(self, report_service: ReportGenerationService):
        self.report_service = report_service

    def run(self, intake: IntakeData, result: AssessmentResult, output_dir: Path, template_path: Path | None) -> ReportArtifact:
        return self.report_service.generate(intake, result, output_dir, template_path)
