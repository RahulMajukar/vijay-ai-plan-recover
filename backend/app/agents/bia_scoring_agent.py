from pathlib import Path

from backend.app.schemas.intake import IntakeData
from backend.app.schemas.scoring import AssessmentResult
from backend.app.services.scoring_service import ScoringService


class BIAScoringAgent:
    name = "bia_scoring_agent"

    def __init__(self, scoring_service: ScoringService):
        self.scoring_service = scoring_service

    def run(self, intake: IntakeData, bcp_xlsx_path: Path | None) -> AssessmentResult:
        options = self.scoring_service.load_bcp_options(bcp_xlsx_path)
        return self.scoring_service.score(intake, options)
