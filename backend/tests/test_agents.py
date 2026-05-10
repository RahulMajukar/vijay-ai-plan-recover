from pathlib import Path

from backend.app.agents.agent import root_agent
from backend.app.agents.orchestrator_agent import OrchestratorAgent
from backend.app.config import Settings
from backend.app.data_access.local_repository import LocalRepository


ROOT = Path(__file__).resolve().parents[2]


def test_orchestrator_runs_end_to_end():
    output_dir = ROOT / "storage" / "test-output" / "orchestrator"
    output_dir.mkdir(parents=True, exist_ok=True)
    settings = Settings(project_root=ROOT, local_storage_dir=str(output_dir.relative_to(ROOT)))
    repository = LocalRepository(settings)
    result, artifacts, issues = OrchestratorAgent(settings, repository).run(
        essentials_json=ROOT / "data" / "samples" / "json.txt",
        bcp_xlsx=ROOT / "data" / "samples" / "Plan and Recover BCP Data Options.xlsx",
        standards_dir=ROOT / "data" / "standards",
        report_template=ROOT / "data" / "templates" / "Report - InsuraCast Evidence Package.docx",
        company_id="demo",
        assessment_id="agent-test",
    )

    assert result.assessment_id == "agent-test"
    assert Path(artifacts.html_path).exists()
    assert repository.get_assessment("agent-test") is not None
    assert all(("guaranteed" + " discount") not in issue.lower() for issue in issues)

    graph_path = output_dir / "tenants" / result.company_id / "assessments" / "agent-test" / "graphrag.json"
    assert graph_path.exists()
    assert root_agent.name == "insuracast_orchestrator"
