from pathlib import Path
from zipfile import ZipFile

from docx import Document
from docx.enum.text import WD_COLOR_INDEX

from backend.agents.insuracast_report_agent import InsuraCastReportAgent
from backend.services.dashboard_renderer import DashboardRenderer
from backend.services.docx_report_renderer import DocxReportRenderer
from backend.services.input_parser import InputParser
from backend.services.report_template_scanner import ReportTemplateScanner
from backend.services.scoring_service import ScoringService
from backend.services.standards_context_service import StandardsContextService


ROOT = Path(__file__).resolve().parents[1]


def test_docx_report_generation_creates_report_dashboard_and_replaces_sample_text(tmp_path, monkeypatch):
    monkeypatch.setenv("USE_MOCK_LLM", "true")
    parser = InputParser()
    essentials = parser.load_essentials_json(ROOT / "data" / "clients" / "client_001" / "essentials.json")
    options = parser.load_bcp_options(ROOT / "data" / "samples" / "Plan and Recover BCP Data Options.xlsx")
    inventory = ReportTemplateScanner().scan(ROOT / "data" / "templates" / "Report - InsuraCast Evidence Package.docx")
    standards = StandardsContextService().load_context(
        ROOT / "data" / "standards" / "ISO 22301 Unique Knowledge Base.docx",
        ROOT / "data" / "standards" / "DRI 10 Professional Practices Unique Knowledge Base.docx",
    )
    scoring, risk_registry = ScoringService().score(essentials, options)
    report = InsuraCastReportAgent().generate(essentials, scoring, standards, inventory)

    renderer = DocxReportRenderer()
    docx_path = renderer.render_docx(report, ROOT / "data" / "templates" / "Report - InsuraCast Evidence Package.docx", tmp_path / "insuracast_evidence_package.docx")
    html_path = renderer.render_html(report, tmp_path / "insuracast_evidence_package.html")
    dashboard_path = DashboardRenderer().render(essentials, scoring, risk_registry, tmp_path / "scoring_dashboard.html")

    assert docx_path.exists()
    assert html_path.exists()
    assert dashboard_path.exists()

    text = extract_docx_text(docx_path)
    assert essentials.profile.company_name in text
    assert "Syracuse Precision Components" not in text
    assert "[AI driven results]" not in text
    assert "Business Score" in text or "Business" in text
    assert "Facility" in text
    assert "Employee" in text
    assert "Cyber" in text
    assert "Underwriter Insights" in text
    assert "Standards Alignment" in text
    assert "Overall, the program evidence supports" in text
    assert "local generation pipeline" not in text
    assert "Gaps / To-Be-Defined" in text
    assert "underwriting" in text.lower()
    assert ("guaranteed" + " discount") not in text.lower()
    assert "iso certified" not in text.lower()
    assert "official certification" not in text.lower()
    assert not has_yellow_highlights(docx_path)
    assert not has_ooxml_placeholder_or_highlight(docx_path)


def extract_docx_text(path: Path) -> str:
    document = Document(str(path))
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def has_yellow_highlights(path: Path) -> bool:
    document = Document(str(path))
    for paragraph in document.paragraphs:
        if any(run.font.highlight_color == WD_COLOR_INDEX.YELLOW for run in paragraph.runs):
            return True
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    if any(run.font.highlight_color == WD_COLOR_INDEX.YELLOW for run in paragraph.runs):
                        return True
    return False


def has_ooxml_placeholder_or_highlight(path: Path) -> bool:
    with ZipFile(path) as archive:
        for name in archive.namelist():
            if not name.startswith("word/") or not name.endswith(".xml"):
                continue
            xml = archive.read(name).decode("utf-8", errors="ignore")
            if "[DISPLAY NAME OF COMPANY]" in xml:
                return True
            if "[DISPLAY DATE PLAN WAS GENERATED]" in xml:
                return True
            if "<w:highlight" in xml:
                return True
    return False
