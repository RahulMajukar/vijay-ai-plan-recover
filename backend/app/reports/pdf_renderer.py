from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from backend.app.schemas.scoring import AssessmentResult


class PDFRenderer:
    def render(self, result: AssessmentResult, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        styles = getSampleStyleSheet()
        doc = SimpleDocTemplate(str(output_path), pagesize=LETTER)
        story = [
            Paragraph("InsuraCast Evidence Package", styles["Title"]),
            Paragraph(
                "This package supports underwriting discussions; it is not certification and does not promise premium reduction.",
                styles["BodyText"],
            ),
            Spacer(1, 12),
            Paragraph("Request Note for Insurance Discount Discussion", styles["Heading2"]),
            Paragraph(
                "The package is evidence to support underwriting discussions and a premium discount support narrative. "
                "It is not a certification.",
                styles["BodyText"],
            ),
            Paragraph(f"Company: {result.company_name}", styles["Heading2"]),
            Paragraph(f"Overall readiness score: {result.overall_readiness_score} ({result.risk_level_label})", styles["BodyText"]),
        ]
        for pillar in result.pillar_scores:
            story.append(Paragraph(f"{pillar.pillar}: {pillar.score} - {pillar.band}", styles["Heading3"]))
            story.append(Paragraph(pillar.explanation, styles["BodyText"]))
        story.append(Paragraph("Risk Registry", styles["Heading2"]))
        for risk in result.risk_registry[:10]:
            story.append(Paragraph(f"{risk.risk}: residual risk {risk.residual_risk_score}; mitigation: {risk.recommended_mitigation}", styles["BodyText"]))
        story.append(Paragraph("Gaps / To-Be-Defined", styles["Heading2"]))
        for gap in result.top_gaps:
            story.append(Paragraph(f"- {gap}", styles["BodyText"]))
        story.append(Paragraph("Recommendations", styles["Heading2"]))
        for rec in result.recommendations:
            story.append(Paragraph(f"- {rec}", styles["BodyText"]))
        doc.build(story)
        return output_path
