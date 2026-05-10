from fastapi.testclient import TestClient

from backend.app.main import app


def test_sample_assessment_api_flow():
    client = TestClient(app)

    assessment = client.post("/api/assess")
    assert assessment.status_code == 200
    assessment_id = assessment.json()["assessment_id"]

    dashboard = client.get(f"/api/assessment/{assessment_id}/dashboard")
    assert dashboard.status_code == 200
    payload = dashboard.json()
    assert payload["overall_readiness_score"] >= 0
    assert {score["pillar"] for score in payload["pillar_scores"]} == {"Business", "Facility", "Employee", "Cyber"}

    risk_registry = client.get(f"/api/assessment/{assessment_id}/risk-registry")
    assert risk_registry.status_code == 200
    assert risk_registry.json()

    report_html = client.get(f"/api/assessment/{assessment_id}/report/html")
    assert report_html.status_code == 200
    assert "supports underwriting discussions" in report_html.text
