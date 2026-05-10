from __future__ import annotations

from pathlib import Path

from backend.app.agents.orchestrator_agent import OrchestratorAgent
from backend.app.config import get_settings
from backend.app.data_access.local_repository import LocalRepository
from backend.app.services.llm_service import GROUNDING_INSTRUCTION


def run_insuracast_assessment(
    essentials_json_path: str,
    bcp_xlsx_path: str = "",
    standards_dir_path: str = "",
    report_template_path: str = "",
    company_id: str = "company",
    assessment_id: str = "",
) -> dict:
    """ADK tool wrapper for running the deterministic InsuraCast assessment."""

    settings = get_settings()
    repository = LocalRepository(settings)
    orchestrator = OrchestratorAgent(settings, repository)
    root = settings.project_root
    essentials = _resolve(root, essentials_json_path)
    bcp = _resolve(root, bcp_xlsx_path) if bcp_xlsx_path else root / "data" / "samples" / "Plan and Recover BCP Data Options.xlsx"
    standards = _resolve(root, standards_dir_path) if standards_dir_path else root / "data" / "standards"
    template = _resolve(root, report_template_path) if report_template_path else root / "data" / "templates" / "Report - InsuraCast Evidence Package.docx"
    result, artifacts, validation_issues = orchestrator.run(
        essentials_json=essentials,
        bcp_xlsx=bcp if bcp.exists() else None,
        standards_dir=standards,
        report_template=template if template.exists() else None,
        company_id=company_id,
        assessment_id=assessment_id or None,
    )
    return {
        "assessment_id": result.assessment_id,
        "company_name": result.company_name,
        "overall_readiness_score": result.overall_readiness_score,
        "risk_level_label": result.risk_level_label,
        "pillar_scores": [score.model_dump() for score in result.pillar_scores],
        "top_gaps": result.top_gaps,
        "report_artifacts": artifacts.model_dump(),
        "validation_issues": validation_issues,
    }


def _resolve(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


try:
    from google.adk.agents.llm_agent import Agent

    settings = get_settings()
    root_agent = Agent(
        model=settings.adk_model,
        name="insuracast_orchestrator",
        description="Runs InsuraCast / Plan & Recover BCP risk scoring and evidence-package generation.",
        instruction=(
            "You are the InsuraCast orchestrator. Use the run_insuracast_assessment tool for assessments. "
            f"{GROUNDING_INSTRUCTION} Numeric scores must come from the deterministic scoring service. "
            "Never promise a premium reduction or claim certification."
        ),
        tools=[run_insuracast_assessment],
    )
except Exception:  # pragma: no cover - local fallback when google-adk is not installed

    class LocalRootAgent:
        name = "insuracast_orchestrator"
        description = "Local fallback for environments without google-adk installed."
        tools = [run_insuracast_assessment]

    root_agent = LocalRootAgent()
