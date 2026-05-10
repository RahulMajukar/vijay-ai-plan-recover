from pathlib import Path

from backend.app.agents.intake_agent import IntakeAgent
from backend.app.services.report_generation_service import ReportGenerationService
from backend.app.services.scoring_service import ScoringService
from docx import Document


ROOT = Path(__file__).resolve().parents[2]


def test_report_generation_creates_artifacts():
    output_dir = ROOT / "storage" / "test-output" / "report-generation"
    output_dir.mkdir(parents=True, exist_ok=True)
    intake = IntakeAgent().parse(ROOT / "data" / "samples" / "json.txt", "demo", "test-assessment")
    result = ScoringService().score(
        intake,
        ScoringService().load_bcp_options(ROOT / "data" / "samples" / "Plan and Recover BCP Data Options.xlsx"),
    )
    artifacts = ReportGenerationService().generate(
        intake,
        result,
        output_dir,
        ROOT / "data" / "templates" / "Report - InsuraCast Evidence Package.docx",
    )

    assert Path(artifacts.html_path).exists()
    assert Path(artifacts.docx_path).exists()
    assert Path(artifacts.pdf_path).exists()
    assert "supports underwriting discussions" in Path(artifacts.html_path).read_text(encoding="utf-8")

    generated_doc = Document(artifacts.docx_path)
    text = "\n".join(paragraph.text for paragraph in generated_doc.paragraphs)
    for table in generated_doc.tables:
        for row in table.rows:
            for cell in row.cells:
                text += "\n" + cell.text
    assert "Syracuse Precision Components" not in text
    assert "[AI driven results]" not in text
