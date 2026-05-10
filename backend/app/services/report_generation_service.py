from pathlib import Path

from backend.app.reports.docx_renderer import DOCXRenderer
from backend.app.reports.html_renderer import HTMLRenderer
from backend.app.reports.pdf_renderer import PDFRenderer
from backend.app.schemas.intake import IntakeData
from backend.app.schemas.report import ReportArtifact
from backend.app.schemas.scoring import AssessmentResult


class ReportGenerationService:
    def __init__(self):
        self.html = HTMLRenderer()
        self.docx = DOCXRenderer()
        self.pdf = PDFRenderer()

    def generate(self, intake: IntakeData, result: AssessmentResult, output_dir: Path, template_path: Path | None = None) -> ReportArtifact:
        html_path = self.html.render(intake, result, output_dir / "report.html")
        docx_path = self.docx.render(intake, result, template_path, output_dir / "InsuraCast Evidence Package.docx")
        pdf_path = self.pdf.render(result, output_dir / "InsuraCast Evidence Package.pdf")
        return ReportArtifact(
            assessment_id=result.assessment_id,
            html_path=str(html_path),
            docx_path=str(docx_path),
            pdf_path=str(pdf_path),
        )
