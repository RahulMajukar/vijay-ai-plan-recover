from __future__ import annotations

import argparse
import json
from pathlib import Path

from dotenv import load_dotenv

from backend.agents.insuracast_report_agent import InsuraCastReportAgent
from backend.services.dashboard_renderer import DashboardRenderer
from backend.services.docx_report_renderer import DocxReportRenderer
from backend.services.input_parser import InputParser
from backend.services.llm_service import LLMService
from backend.services.report_template_scanner import ReportTemplateScanner
from backend.services.scoring_service import ScoringService
from backend.services.standards_context_service import StandardsContextService


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    args = parse_args()
    load_dotenv(ROOT / ".env")

    data_dir = resolve_path(args.data_dir or "data")
    client_json = resolve_path(args.client_json)
    output_dir = resolve_path(args.output_dir)
    iso_path = resolve_path(args.iso_docx or data_dir / "standards" / "ISO 22301 Unique Knowledge Base.docx")
    dri_path = resolve_path(args.dri_docx or data_dir / "standards" / "DRI 10 Professional Practices Unique Knowledge Base.docx")
    excel_path = resolve_path(args.bcp_xlsx or data_dir / "samples" / "Plan and Recover BCP Data Options.xlsx")
    template_path = resolve_path(args.template or data_dir / "templates" / "Report - InsuraCast Evidence Package.docx")

    output_dir.mkdir(parents=True, exist_ok=True)

    parser = InputParser()
    scanner = ReportTemplateScanner()
    standards_service = StandardsContextService()
    scoring_service = ScoringService()
    llm_service = LLMService.from_env()
    report_agent = InsuraCastReportAgent(llm_service=llm_service)
    report_renderer = DocxReportRenderer()
    dashboard_renderer = DashboardRenderer()

    inventory = scanner.scan(template_path)
    backend_inventory_path = ROOT / "backend" / "report_template_analysis" / "yellow_highlight_inventory.json"
    output_inventory_path = output_dir / "yellow_highlight_inventory.json"
    scanner.write_inventory(inventory, backend_inventory_path)
    scanner.write_inventory(inventory, output_inventory_path)

    essentials = parser.load_essentials_json(client_json)
    bcp_options = parser.load_bcp_options(excel_path)
    standards_context = standards_service.load_context(iso_path, dri_path)
    scoring_summary, risk_registry = scoring_service.score(essentials, bcp_options)
    report_model = report_agent.generate(essentials, scoring_summary, standards_context, inventory)

    docx_path = report_renderer.render_docx(report_model, template_path, output_dir / "insuracast_evidence_package.docx")
    html_path = report_renderer.render_html(report_model, output_dir / "insuracast_evidence_package.html")
    dashboard_path = dashboard_renderer.render(essentials, scoring_summary, risk_registry, output_dir / "scoring_dashboard.html")
    scoring_path = write_json(output_dir / "scoring_summary.json", scoring_summary.model_dump(mode="json"))
    risk_path = write_json(output_dir / "risk_registry.json", [item.model_dump(mode="json") for item in risk_registry])

    print("Generated InsuraCast Phase 1 evidence package files:")
    for label, path in [
        ("DOCX report", docx_path),
        ("HTML report", html_path),
        ("Scoring dashboard", dashboard_path),
        ("Scoring summary JSON", scoring_path),
        ("Risk registry JSON", risk_path),
        ("Yellow highlight inventory", output_inventory_path),
        ("Template analysis inventory", backend_inventory_path),
    ]:
        print(f"- {label}: {path}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a local InsuraCast Evidence Package for one client Essentials JSON.")
    parser.add_argument("--client-json", required=True, help="Path to the selected client Essentials JSON.")
    parser.add_argument("--output-dir", required=True, help="Folder where report outputs should be written.")
    parser.add_argument("--data-dir", default="data", help="Project data directory. Defaults to data.")
    parser.add_argument("--iso-docx", default=None, help="Optional path to ISO 22301 DOCX.")
    parser.add_argument("--dri-docx", default=None, help="Optional path to DRI 10 Professional Practices DOCX.")
    parser.add_argument("--bcp-xlsx", default=None, help="Optional path to BCP scoring/recovery options workbook.")
    parser.add_argument("--template", default=None, help="Optional path to InsuraCast report template DOCX.")
    return parser.parse_args()


def resolve_path(value: str | Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return (ROOT / path).resolve()


def write_json(path: Path, payload) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


if __name__ == "__main__":
    main()
