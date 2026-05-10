from pathlib import Path

from backend.services.input_parser import InputParser
from backend.services.scoring_service import ScoringService


ROOT = Path(__file__).resolve().parents[1]


def test_scoring_output_contains_four_pillars_and_threat_rows():
    parser = InputParser()
    essentials = parser.load_essentials_json(ROOT / "data" / "clients" / "client_001" / "essentials.json")
    options = parser.load_bcp_options(ROOT / "data" / "samples" / "Plan and Recover BCP Data Options.xlsx")
    scoring, risk_registry = ScoringService().score(essentials, options)

    assert {"Business", "Facility", "Employee", "Cyber"}.issubset(scoring.scores)
    assert scoring.overall_readiness_score >= 0
    assert scoring.overall_readiness_score <= 100
    assert risk_registry
    assert all(risk.likelihood >= 1 and risk.impact >= 1 for risk in risk_registry)
    assert not any(risk.controls == "No" and risk.residual_risk_score >= 100 for risk in risk_registry)
    assert all(risk.residual_risk_score <= 95 for risk in risk_registry if risk.controls == "To-Be-Defined")
    assert ("guaranteed" + " discount") not in str(scoring.model_dump()).lower()

    scoring_again, risk_registry_again = ScoringService().score(essentials, options)
    assert scoring.model_dump() == scoring_again.model_dump()
    assert [risk.model_dump() for risk in risk_registry] == [risk.model_dump() for risk in risk_registry_again]


def test_gaps_are_generated_when_data_is_missing(tmp_path):
    client_json = tmp_path / "essentials.json"
    client_json.write_text('{"step1_company": {"company_name": "Sparse Test Co"}}', encoding="utf-8")
    parser = InputParser()
    essentials = parser.load_essentials_json(client_json)
    options = parser.load_bcp_options(ROOT / "data" / "samples" / "Plan and Recover BCP Data Options.xlsx")
    scoring, risk_registry = ScoringService().score(essentials, options)

    assert scoring.top_gaps
    assert any("To-Be-Defined" in gap.missing_evidence or "missing" in gap.missing_evidence.lower() for gap in scoring.top_gaps)
    assert risk_registry
