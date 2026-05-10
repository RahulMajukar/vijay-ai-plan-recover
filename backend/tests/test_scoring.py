from pathlib import Path

from backend.app.agents.intake_agent import IntakeAgent
from backend.app.services.scoring_service import ScoringService


ROOT = Path(__file__).resolve().parents[2]


def test_scoring_generates_four_pillars():
    intake = IntakeAgent().parse(ROOT / "data" / "samples" / "json.txt", "demo", "test-assessment")
    service = ScoringService()
    options = service.load_bcp_options(ROOT / "data" / "samples" / "Plan and Recover BCP Data Options.xlsx")
    result = service.score(intake, options)

    assert result.overall_readiness_score >= 0
    assert result.overall_readiness_score <= 100
    assert {score.pillar for score in result.pillar_scores} == {"Business", "Facility", "Employee", "Cyber"}
    assert result.risk_registry
    assert ("guaranteed" + " discount") not in result.underwriting_summary.lower()


def test_intake_parses_sample_applications():
    intake = IntakeAgent().parse(ROOT / "data" / "samples" / "json.txt", "demo", "test-assessment")
    assert intake.applications
    assert all(app.application for app in intake.applications)
