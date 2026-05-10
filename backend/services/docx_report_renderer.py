from __future__ import annotations

from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from lxml import etree
from jinja2 import Template

from backend.schemas.report_model import EvidencePackageReportModel


HIGHLIGHT_COLORS = {WD_COLOR_INDEX.YELLOW, WD_COLOR_INDEX.BRIGHT_GREEN}
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
W_T = f"{{{W_NS}}}t"
A_T = f"{{{A_NS}}}t"
W_P = f"{{{W_NS}}}p"
A_P = f"{{{A_NS}}}p"
W_HIGHLIGHT = f"{{{W_NS}}}highlight"


class DocxReportRenderer:
    def render_docx(self, report: EvidencePackageReportModel, template_path: Path | str, output_path: Path | str) -> Path:
        template = Path(template_path)
        if not template.exists():
            raise FileNotFoundError(f"Report template not found: {template}")
        document = Document(str(template))
        self._replace_highlighted_content(document, report)
        self._clear_all_highlights(document)
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        document.save(str(path))
        self._replace_ooxml_placeholders_and_highlights(path, report)
        return path

    def render_html(self, report: EvidencePackageReportModel, output_path: Path | str) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(Template(REPORT_HTML_TEMPLATE).render(report=report), encoding="utf-8")
        return path

    def _configure_document(self, document: Document) -> None:
        section = document.sections[0]
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = section.page_height, section.page_width
        section.top_margin = Inches(0.45)
        section.bottom_margin = Inches(0.45)
        section.left_margin = Inches(0.45)
        section.right_margin = Inches(0.45)

        normal = document.styles["Normal"]
        normal.font.name = "Arial"
        normal.font.size = Pt(9.5)

        for style_name, size in [("Title", 22), ("Heading 1", 14), ("Heading 2", 11), ("Heading 3", 10)]:
            try:
                style = document.styles[style_name]
            except KeyError:
                continue
            style.font.name = "Arial"
            style.font.size = Pt(size)

    def _build_clean_report(self, document: Document, report: EvidencePackageReportModel) -> None:
        title = document.add_paragraph()
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_run = title.add_run("InsuraCast Evidence Package")
        title_run.bold = True
        title_run.font.size = Pt(22)

        subtitle = document.add_paragraph()
        subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
        subtitle.add_run(f"Company: {report.company_name}").bold = True
        subtitle.add_run(f"\nDATE: {report.generated_date}")

        purpose = document.add_paragraph(
            "Carrier-facing evidence package to support underwriting discussions and a premium discount support narrative."
        )
        purpose.alignment = WD_ALIGN_PARAGRAPH.CENTER
        purpose.paragraph_format.space_after = Pt(12)

        self._add_heading(document, "5.1 Request Note", 1)
        document.add_paragraph(report.request_note)

        self._add_heading(document, "5.2 Executive Summary", 1)
        document.add_paragraph(report.executive_summary.body)
        for bullet in report.executive_summary.bullets:
            self._safe_paragraph(document, bullet, "List Bullet")

        self._add_heading(document, "5.3 Business Profile", 1)
        document.add_paragraph(report.business_profile.body)

        self._add_heading(document, "5.4 Program Overview", 1)
        document.add_paragraph(report.program_overview.body)
        document.add_paragraph(
            f"Overall readiness score: {report.overall_readiness_score}. The score is deterministic and derived from the Essentials JSON and Excel recovery data."
        )

        document.add_page_break()
        self._add_heading(document, "5.5 Four-Pillar Score Summary", 1)
        self._add_score_summary_table(document, report)

        self._add_heading(document, "5.6 Disruption Likelihood", 1)
        document.add_paragraph(report.disruption_likelihood_summary)
        self._add_disruption_table(document, report)
        self._add_underwriter_insights(document, "Disruption Likelihood", report.underwriter_insights.get("Disruption Likelihood", []))

        self._add_heading(document, "5.7 Loss Size and Duration", 1)
        document.add_paragraph(report.loss_size_duration_summary)
        self._add_heading(document, "Critical Processes and RTOs", 2)
        for line in report.critical_process_lines:
            self._safe_paragraph(document, line, "List Bullet")
        self._add_heading(document, "Application/Data RTO/RPO", 2)
        for line in report.application_lines:
            self._safe_paragraph(document, line, "List Bullet")
        self._add_heading(document, "Downtime Curve", 2)
        for line in report.downtime_curve_lines:
            self._safe_paragraph(document, line, "List Bullet")
        self._add_heading(document, "Period of Restoration Drivers", 2)
        for line in report.restoration_driver_lines:
            self._safe_paragraph(document, line, "List Bullet")
        self._add_underwriter_insights(document, "Loss Size and Duration", report.underwriter_insights.get("Loss Size and Duration", []))

        self._add_heading(document, "5.8 Operational Discipline", 1)
        document.add_paragraph(report.operational_discipline_summary)
        for line in report.operational_discipline_evidence:
            self._safe_paragraph(document, line, "List Bullet")
        self._add_underwriter_insights(document, "Operational Discipline", report.underwriter_insights.get("Operational Discipline", []))

        document.add_page_break()
        self._add_heading(document, "5.9 Standards Alignment", 1)
        self._add_standards_alignment_table(document, report)

        document.add_page_break()
        self._add_heading(document, "5.10 Risk Registry", 1)
        self._add_risk_registry_table(document, report)

        document.add_page_break()
        self._add_heading(document, "5.11 Gaps and Recommendations", 1)
        self._add_gaps_table(document, report)

        self._add_heading(document, "5.12 Premium Discount Support Narrative", 1)
        document.add_paragraph(report.premium_discount_support_narrative)

    def _add_score_summary_table(self, document: Document, report: EvidencePackageReportModel) -> None:
        table = document.add_table(rows=1, cols=5)
        self._set_row(table.rows[0], ["Pillar", "Score", "Band", "Insurance line", "Gap / next action"])
        for score in report.four_pillar_summary:
            self._set_row(table.add_row(), [score.pillar, str(score.score), score.band, score.insurance_line, score.next_action])
        self._format_table(table, font_size=8, widths=[1.05, 0.65, 2.1, 2.25, 4.0], center_columns={1})

    def _add_disruption_table(self, document: Document, report: EvidencePackageReportModel) -> None:
        table = document.add_table(rows=1, cols=7)
        self._set_row(table.rows[0], ["Risk/threat", "Pillar", "L", "I", "Control", "Residual", "Potential loss drivers"])
        for risk in report.risk_registry[:5]:
            self._set_row(
                table.add_row(),
                [
                    risk.threat,
                    risk.pillar,
                    str(risk.likelihood),
                    str(risk.impact),
                    risk.controls,
                    str(risk.residual_risk_score),
                    "; ".join(risk.potential_loss_drivers),
                ],
            )
        self._format_table(table, font_size=7.5, widths=[2.55, 1.0, 0.35, 0.35, 1.55, 0.7, 3.5], center_columns={1, 2, 3, 5})

    def _add_standards_alignment_table(self, document: Document, report: EvidencePackageReportModel) -> None:
        table = document.add_table(rows=1, cols=5)
        self._set_row(table.rows[0], ["Standard", "Clause/Practice", "Topic", "Evidence components", "Gaps / To-Be-Defined"])
        for item in report.standards_alignment:
            self._set_row(
                table.add_row(),
                [item.standard, item.clause_or_practice, item.topic, item.evidence_components, item.gap_or_to_be_defined],
            )
        self._format_table(table, font_size=7.5, widths=[1.25, 1.25, 1.7, 3.25, 2.6], center_columns={0, 1})

    def _add_risk_registry_table(self, document: Document, report: EvidencePackageReportModel) -> None:
        table = document.add_table(rows=1, cols=5)
        self._set_row(table.rows[0], ["Risk/threat", "Pillar", "Residual", "Insurance relevance", "Recommended mitigation"])
        for risk in report.risk_registry[:10]:
            self._set_row(
                table.add_row(),
                [risk.threat, risk.pillar, str(risk.residual_risk_score), risk.insurance_relevance, risk.recommended_mitigation],
            )
        self._format_table(table, font_size=7.5, widths=[2.35, 0.9, 0.65, 3.0, 3.15], center_columns={1, 2})

    def _add_gaps_table(self, document: Document, report: EvidencePackageReportModel) -> None:
        table = document.add_table(rows=1, cols=4)
        self._set_row(table.rows[0], ["Missing evidence", "Why carrier cares", "Recommended next action", "Priority"])
        for item in report.gaps_and_recommendations:
            self._set_row(table.add_row(), [item.missing_evidence, item.why_carrier_cares, item.recommended_next_action, item.priority])
        self._format_table(table, font_size=8, widths=[2.65, 2.55, 3.4, 1.45], center_columns={3})

    def _add_underwriter_insights(self, document: Document, title: str, insights: list[str]) -> None:
        if not insights:
            return
        self._add_heading(document, "Underwriter Insights", 2)
        for insight in insights:
            self._safe_paragraph(document, insight, "List Bullet")

    def _add_heading(self, document: Document, text: str, level: int) -> None:
        paragraph = document.add_heading(text, level=level)
        paragraph.paragraph_format.keep_with_next = True
        paragraph.paragraph_format.space_before = Pt(10 if level == 1 else 6)
        paragraph.paragraph_format.space_after = Pt(4)

    def _insert_cover_page(self, document: Document, report: EvidencePackageReportModel) -> None:
        if not document.paragraphs:
            return
        first = document.paragraphs[0]
        title = first.insert_paragraph_before("InsuraCast Evidence Package")
        self._safe_style(title, "Title")
        subtitle = first.insert_paragraph_before(f"Company: {report.company_name}")
        self._safe_style(subtitle, "Subtitle")
        first.insert_paragraph_before(f"DATE: {report.generated_date}")
        first.insert_paragraph_before("Carrier-facing evidence package to support underwriting discussions")
        note = first.insert_paragraph_before(
            "This report summarizes business continuity readiness, risk posture, disruption likelihood, expected loss size and duration, operational discipline, standards alignment, gaps, and premium discount support narrative."
        )
        note.paragraph_format.space_after = Inches(0.1)
        breaker = first.insert_paragraph_before("")
        breaker.add_run().add_break(WD_BREAK.PAGE)

    def _replace_highlighted_content(self, document: Document, report: EvidencePackageReportModel) -> None:
        counters = {
            "process": 0,
            "application": 0,
            "curve": 0,
            "driver": 0,
            "risk": 0,
            "loss": 0,
            "discipline": 0,
        }
        paragraphs = document.paragraphs
        for index, paragraph in enumerate(paragraphs):
            if not self._paragraph_has_highlight(paragraph):
                continue
            paragraph_text = paragraph.text.strip().lower()
            if "insured:" in paragraph_text and "profile:" in paragraph_text:
                self._replace_highlighted_run_groups(paragraph, self._business_profile_replacements(report))
                continue
            replacement = self._replacement_for_paragraph(paragraphs, index, report, counters)
            self._replace_highlighted_runs_text(paragraph, replacement)
        self._replace_highlighted_tables(document, report)

    def _replacement_for_paragraph(self, paragraphs, index: int, report: EvidencePackageReportModel, counters: dict[str, int]) -> str:
        text = paragraphs[index].text.strip().lower()
        section = self._nearest_section(paragraphs, index).lower()
        subheading = self._nearest_subheading(paragraphs, index).lower()

        if "insured:" in text or "business profile" in section:
            return report.business_profile.body
        if "overall" in text or "program overview" in section:
            return report.program_overview.body
        if "assumptions for severity" in text:
            return report.loss_size_duration_summary
        if "critical processes and rtos" in subheading:
            return self._next_line(report.critical_process_lines, counters, "process")
        if "technology and data" in subheading:
            return self._next_line(report.application_lines, counters, "application")
        if "downtime curve" in text and "main" in text:
            first_process = report.critical_process_lines[0] if report.critical_process_lines else "To-Be-Defined"
            return first_process
        if "downtime curve" in subheading or text.startswith(("4", "1 day", "2", "5")):
            return self._next_line(report.downtime_curve_lines, counters, "curve")
        if "period of restoration" in subheading:
            return self._next_line(report.restoration_driver_lines, counters, "driver")
        if "disruption likelihood" in section or "highest residual risk" in text or "cyber is" in text:
            return self._next_line(report.underwriter_insights.get("Disruption Likelihood", []), counters, "risk")
        if "loss size and duration" in section:
            return self._next_line(report.underwriter_insights.get("Loss Size and Duration", []), counters, "loss")
        if "operational discipline" in section:
            discipline_lines = report.operational_discipline_evidence + report.underwriter_insights.get("Operational Discipline", [])
            return self._next_line(discipline_lines, counters, "discipline")
        return report.premium_discount_support_narrative

    def _replace_highlighted_tables(self, document: Document, report: EvidencePackageReportModel) -> None:
        for table_index, table in enumerate(document.tables):
            if not table.rows:
                continue
            headers = [cell.text.strip().lower() for cell in table.rows[0].cells]
            joined_headers = " ".join(headers)
            if "threat" in joined_headers and "likelihood" in joined_headers:
                self._populate_threat_table(table, report)
                continue
            for row in table.rows:
                for cell in row.cells:
                    if any(self._paragraph_has_highlight(paragraph) for paragraph in cell.paragraphs):
                        replacement = "Company-specific evidence is summarized in the generated carrier evidence package."
                        if table_index == 0:
                            replacement = report.disruption_likelihood_summary
                        self._replace_cell_text(cell, replacement)

    def _populate_threat_table(self, table, report: EvidencePackageReportModel) -> None:
        headers = ["Threat", "Likelihood", "Impact", "Control", "Risk score", "Potential loss drivers"]
        for index, header in enumerate(headers[: len(table.rows[0].cells)]):
            self._replace_cell_text(table.rows[0].cells[index], header)
        while len(table.rows) < 6:
            table.add_row()
        for row_index in range(1, len(table.rows)):
            risk = report.risk_registry[row_index - 1] if row_index - 1 < len(report.risk_registry) else None
            values = (
                [
                    self._short_threat(risk.threat),
                    str(risk.likelihood),
                    str(risk.impact),
                    self._table_control_label(risk.controls),
                    str(risk.residual_risk_score),
                    "; ".join(risk.potential_loss_drivers[:2]),
                ]
                if risk
                else ["To-Be-Defined", "", "", "", "", ""]
            )
            for column_index, cell in enumerate(table.rows[row_index].cells):
                self._replace_cell_text(cell, values[column_index] if column_index < len(values) else "")

    def _short_threat(self, threat: str) -> str:
        for prefix in ["Critical process disruption: ", "Application/data outage: ", "Facility/equipment outage: "]:
            if threat.startswith(prefix):
                return threat[len(prefix) :]
        return threat

    def _table_control_label(self, controls: str) -> str:
        if controls == "Partial":
            return "Yes"
        return controls

    def _append_generated_report(self, document: Document, report: EvidencePackageReportModel) -> None:
        document.add_page_break()
        document.add_heading("Generated Carrier Evidence Package", level=1)
        document.add_heading("Request Note", level=2)
        document.add_paragraph(report.request_note)

        self._add_section(document, report.executive_summary)
        self._add_section(document, report.business_profile)
        self._add_section(document, report.program_overview)

        document.add_heading("Four-Pillar Score Summary", level=2)
        score_table = document.add_table(rows=1, cols=5)
        self._set_row(score_table.rows[0], ["Pillar", "Score", "Band", "Insurance line", "Gap / next action"])
        for score in report.four_pillar_summary:
            self._set_row(score_table.add_row(), [score.pillar, str(score.score), score.band, score.insurance_line, score.next_action])
        self._format_table(score_table, font_size=8)

        document.add_paragraph(f"Overall readiness score: {report.overall_readiness_score}")

        document.add_heading("Disruption Likelihood", level=2)
        document.add_paragraph(report.disruption_likelihood_summary)
        risk_table = document.add_table(rows=1, cols=6)
        self._set_row(
            risk_table.rows[0],
            ["Risk/threat", "Pillar", "Likelihood", "Impact", "Control", "Residual score"],
        )
        for risk in report.risk_registry[:10]:
            self._set_row(
                risk_table.add_row(),
                [
                    risk.threat,
                    risk.pillar,
                    str(risk.likelihood),
                    str(risk.impact),
                    risk.controls,
                    str(risk.residual_risk_score),
                ],
            )
        self._format_table(risk_table, font_size=8)

        document.add_heading("Risk Registry Insurance Relevance and Mitigation", level=3)
        relevance_table = document.add_table(rows=1, cols=3)
        self._set_row(relevance_table.rows[0], ["Risk/threat", "Insurance relevance", "Recommended mitigation"])
        for risk in report.risk_registry[:10]:
            self._set_row(
                relevance_table.add_row(),
                [
                    risk.threat,
                    risk.insurance_relevance,
                    risk.recommended_mitigation,
                ],
            )
        self._format_table(relevance_table, font_size=8)

        document.add_heading("Loss Size and Duration", level=2)
        document.add_paragraph(report.loss_size_duration_summary)
        document.add_heading("Critical Processes and RTOs", level=3)
        for line in report.critical_process_lines:
            self._safe_paragraph(document, line, "List Bullet")
        document.add_heading("Application/Data RTO/RPO", level=3)
        for line in report.application_lines:
            self._safe_paragraph(document, line, "List Bullet")
        document.add_heading("Downtime Curve", level=3)
        for line in report.downtime_curve_lines:
            self._safe_paragraph(document, line, "List Bullet")
        document.add_heading("Period of Restoration Drivers", level=3)
        for line in report.restoration_driver_lines:
            self._safe_paragraph(document, line, "List Bullet")

        document.add_heading("Operational Discipline", level=2)
        document.add_paragraph(report.operational_discipline_summary)
        for line in report.operational_discipline_evidence:
            self._safe_paragraph(document, line, "List Bullet")

        document.add_heading("Standards Alignment", level=2)
        standards_table = document.add_table(rows=1, cols=5)
        self._set_row(standards_table.rows[0], ["Standard", "Clause/Practice", "Topic", "Evidence components", "Gaps / To-Be-Defined"])
        for item in report.standards_alignment:
            self._set_row(
                standards_table.add_row(),
                [item.standard, item.clause_or_practice, item.topic, item.evidence_components, item.gap_or_to_be_defined],
            )
        self._format_table(standards_table, font_size=8)

        document.add_heading("Gaps and Recommendations", level=2)
        gap_table = document.add_table(rows=1, cols=4)
        self._set_row(gap_table.rows[0], ["Missing evidence", "Why carrier cares", "Recommended next action", "Priority"])
        for item in report.gaps_and_recommendations:
            self._set_row(gap_table.add_row(), [item.missing_evidence, item.why_carrier_cares, item.recommended_next_action, item.priority])
        self._format_table(gap_table, font_size=8)

        document.add_heading("Premium Discount Support Narrative", level=2)
        document.add_paragraph(report.premium_discount_support_narrative)

    def _add_section(self, document: Document, section) -> None:
        document.add_heading(section.title, level=2)
        if section.body:
            document.add_paragraph(section.body)
        for bullet in section.bullets:
            self._safe_paragraph(document, bullet, "List Bullet")

    def _set_row(self, row, values: list[str]) -> None:
        for index, cell in enumerate(row.cells):
            cell.text = values[index] if index < len(values) else ""

    def _format_table(self, table, font_size: float = 9, widths: list[float] | None = None, center_columns: set[int] | None = None) -> None:
        center_columns = center_columns or set()
        table.autofit = False
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        try:
            table.style = "Table Grid"
        except KeyError:
            pass
        for row_index, row in enumerate(table.rows):
            for column_index, cell in enumerate(row.cells):
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                if widths and column_index < len(widths):
                    self._set_cell_width(cell, widths[column_index])
                self._set_cell_padding(cell, top=65, left=80, bottom=65, right=80)
                for paragraph in cell.paragraphs:
                    paragraph.paragraph_format.space_before = Pt(0)
                    paragraph.paragraph_format.space_after = Pt(0)
                    paragraph.paragraph_format.line_spacing = 1.05
                    if column_index in center_columns:
                        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    else:
                        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    for run in paragraph.runs:
                        run.font.size = Pt(font_size)
                        if row_index == 0:
                            run.bold = True
                if row_index == 0:
                    self._shade_cell(cell, "D9E8F5")

    def _set_cell_width(self, cell, width_inches: float) -> None:
        width_twips = int(width_inches * 1440)
        cell.width = Inches(width_inches)
        tc_pr = cell._tc.get_or_add_tcPr()
        tc_w = tc_pr.first_child_found_in("w:tcW")
        if tc_w is None:
            tc_w = OxmlElement("w:tcW")
            tc_pr.append(tc_w)
        tc_w.set(qn("w:w"), str(width_twips))
        tc_w.set(qn("w:type"), "dxa")

    def _set_cell_padding(self, cell, top: int = 65, left: int = 80, bottom: int = 65, right: int = 80) -> None:
        tc_pr = cell._tc.get_or_add_tcPr()
        tc_mar = tc_pr.first_child_found_in("w:tcMar")
        if tc_mar is None:
            tc_mar = OxmlElement("w:tcMar")
            tc_pr.append(tc_mar)
        for side, value in [("top", top), ("left", left), ("bottom", bottom), ("right", right)]:
            node = tc_mar.find(qn(f"w:{side}"))
            if node is None:
                node = OxmlElement(f"w:{side}")
                tc_mar.append(node)
            node.set(qn("w:w"), str(value))
            node.set(qn("w:type"), "dxa")

    def _shade_cell(self, cell, fill: str) -> None:
        tc_pr = cell._tc.get_or_add_tcPr()
        shading = tc_pr.first_child_found_in("w:shd")
        if shading is None:
            shading = OxmlElement("w:shd")
            tc_pr.append(shading)
        shading.set(qn("w:fill"), fill)

    def _paragraph_has_highlight(self, paragraph) -> bool:
        return any(run.font.highlight_color in HIGHLIGHT_COLORS for run in paragraph.runs)

    def _replace_paragraph_text(self, paragraph, text: str) -> None:
        if not paragraph.runs:
            paragraph.add_run(text)
        else:
            paragraph.runs[0].text = text
            for run in paragraph.runs[1:]:
                run.text = ""
        for run in paragraph.runs:
            run.font.highlight_color = None

    def _replace_highlighted_runs_text(self, paragraph, text: str) -> None:
        self._replace_highlighted_run_groups(paragraph, [text])

    def _replace_highlighted_run_groups(self, paragraph, replacements: list[str]) -> None:
        groups = []
        current_group = []
        for run in paragraph.runs:
            if run.font.highlight_color in HIGHLIGHT_COLORS:
                current_group.append(run)
            elif current_group:
                groups.append(current_group)
                current_group = []
        if current_group:
            groups.append(current_group)

        if not groups:
            text = replacements[0] if replacements else ""
            self._replace_paragraph_text(paragraph, text)
            return

        for group_index, group in enumerate(groups):
            replacement = replacements[group_index] if group_index < len(replacements) else ""
            replacement = self._avoid_duplicate_trailing_punctuation(paragraph.runs, group, replacement)
            group[0].text = replacement
            group[0].font.highlight_color = None
            for run in group[1:]:
                run.text = ""
                run.font.highlight_color = None

    def _avoid_duplicate_trailing_punctuation(self, runs, group, replacement: str) -> str:
        if not replacement:
            return replacement
        try:
            last_index = list(runs).index(group[-1])
        except ValueError:
            return replacement
        next_text = ""
        for run in list(runs)[last_index + 1 :]:
            if run.text:
                next_text = run.text.lstrip()
                if next_text:
                    break
        if not next_text:
            return replacement
        next_char = next_text[0]
        trimmed = replacement.rstrip()
        if next_char in ".;:" and trimmed.endswith(next_char):
            return trimmed[:-1] + replacement[len(trimmed) :]
        return replacement

    def _business_profile_replacements(self, report: EvidencePackageReportModel) -> list[str]:
        profile = report.business_profile.body
        prefix = f"{report.company_name} is profiled as "
        if profile.startswith(prefix):
            profile = profile[len(prefix) :]
        return [f" {report.company_name}\n", f" {profile}"]

    def _replace_cell_text(self, cell, text: str) -> None:
        cell.text = text
        for paragraph in cell.paragraphs:
            for run in paragraph.runs:
                run.font.highlight_color = None

    def _clear_all_highlights(self, document: Document) -> None:
        for paragraph in document.paragraphs:
            for run in paragraph.runs:
                run.font.highlight_color = None
        for table in document.tables:
            for row in table.rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        for run in paragraph.runs:
                            run.font.highlight_color = None

    def _replace_ooxml_placeholders_and_highlights(self, docx_path: Path, report: EvidencePackageReportModel) -> None:
        replacements = {
            "[DISPLAY NAME OF COMPANY]": report.company_name,
            "[DISPLAY DATE PLAN WAS GENERATED]": report.generated_date,
        }
        temp_dir = docx_path.parent.parent / ".docx_postprocess_tmp"
        temp_dir.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(delete=False, suffix=".docx", dir=str(temp_dir)) as temp_file:
            temp_path = Path(temp_file.name)

        with ZipFile(docx_path, "r") as source, ZipFile(temp_path, "w", ZIP_DEFLATED) as target:
            for item in source.infolist():
                data = source.read(item.filename)
                if item.filename.startswith("word/") and item.filename.endswith(".xml"):
                    data = self._rewrite_xml_part(data, replacements)
                target.writestr(item, data)

        try:
            temp_path.replace(docx_path)
        except PermissionError:
            try:
                docx_path.write_bytes(temp_path.read_bytes())
                try:
                    temp_path.unlink(missing_ok=True)
                except PermissionError:
                    pass
            except PermissionError as exc:
                raise PermissionError(
                    f"Could not update {docx_path}. Close the DOCX if it is open in Word, then rerun the report command."
                ) from exc

    def _rewrite_xml_part(self, data: bytes, replacements: dict[str, str]) -> bytes:
        try:
            root = etree.fromstring(data)
        except etree.XMLSyntaxError:
            return data

        changed = False
        for highlight in list(root.iter(W_HIGHLIGHT)):
            parent = highlight.getparent()
            if parent is not None:
                parent.remove(highlight)
                changed = True

        paragraphs = [element for element in root.iter() if element.tag in {W_P, A_P}]
        for paragraph in paragraphs:
            text_nodes = [node for node in paragraph.iter() if node.tag in {W_T, A_T}]
            if not text_nodes:
                continue
            original = "".join(node.text or "" for node in text_nodes)
            updated = original
            for placeholder, value in replacements.items():
                updated = updated.replace(placeholder, value)
            if updated == original:
                continue
            text_nodes[0].text = updated
            for node in text_nodes[1:]:
                node.text = ""
            changed = True

        if not changed:
            return data
        return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

    def _nearest_section(self, paragraphs, index: int) -> str:
        known = {
            "executive summary",
            "business profile",
            "program overview",
            "disruption likelihood",
            "loss size and duration",
            "operational discipline",
            "standards alignment",
        }
        for pos in range(index, -1, -1):
            text = paragraphs[pos].text.strip()
            lower = text.lower()
            for name in known:
                if name in lower:
                    return name
            style_name = paragraphs[pos].style.name.lower() if paragraphs[pos].style else ""
            if style_name.startswith("heading") and lower == "underwriter insights":
                continue
        return ""

    def _nearest_subheading(self, paragraphs, index: int) -> str:
        headings = {
            "critical processes and rtos",
            "technology and data (rto/rpo)",
            "period of restoration drivers (what extends claims)",
        }
        main_headings = {
            "executive summary",
            "business profile",
            "program overview",
            "disruption likelihood",
            "loss size and duration",
            "operational discipline",
            "standards alignment",
        }
        for pos in range(index, -1, -1):
            text = paragraphs[pos].text.strip().lower()
            if text in headings or text.startswith("downtime curve"):
                return text
            if text == "underwriter insights" or any(name in text for name in main_headings):
                return ""
            style_name = paragraphs[pos].style.name.lower() if paragraphs[pos].style else ""
            if style_name.startswith("heading") and (text == "underwriter insights" or any(name in text for name in main_headings)):
                return ""
        return ""

    def _next_line(self, lines: list[str], counters: dict[str, int], key: str) -> str:
        index = counters[key]
        counters[key] += 1
        if index < len(lines):
            return lines[index]
        return "Additional detail: To-Be-Defined."

    def _safe_style(self, paragraph, style: str) -> None:
        try:
            paragraph.style = style
        except KeyError:
            pass

    def _safe_paragraph(self, document: Document, text: str, style: str) -> None:
        paragraph = document.add_paragraph(text)
        try:
            paragraph.style = style
        except KeyError:
            pass


REPORT_HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>InsuraCast Evidence Package - {{ report.company_name }}</title>
  <style>
    body { font-family: Arial, sans-serif; color: #172033; margin: 0; background: #f7f8fa; line-height: 1.45; }
    main { max-width: 1180px; margin: 0 auto; padding: 36px 28px 64px; background: #fff; min-height: 100vh; }
    h1, h2, h3 { color: #17324d; margin-bottom: 8px; }
    h1 { font-size: 32px; margin-top: 0; }
    h2 { border-top: 1px solid #d8dee7; padding-top: 22px; margin-top: 28px; }
    .muted { color: #5b677a; }
    .note { border-left: 4px solid #2d6cdf; background: #eef4ff; padding: 12px 14px; }
    .score-grid { display: grid; grid-template-columns: repeat(4, minmax(150px, 1fr)); gap: 12px; margin: 16px 0; }
    .score-card { border: 1px solid #d9e0ea; border-radius: 8px; padding: 14px; background: #fbfcfe; }
    .score { font-size: 30px; font-weight: 700; color: #17324d; }
    table { width: 100%; border-collapse: collapse; margin: 14px 0 22px; font-size: 14px; }
    th, td { border: 1px solid #d9e0ea; padding: 8px; vertical-align: top; }
    th { background: #edf2f7; text-align: left; }
    ul { padding-left: 22px; }
  </style>
</head>
<body>
<main>
  <h1>InsuraCast Evidence Package</h1>
  <p class="muted">{{ report.company_name }} | Generated {{ report.generated_date }}</p>
  <p class="note">{{ report.request_note }}</p>

  <h2>Executive Summary</h2>
  <p>{{ report.executive_summary.body }}</p>
  <ul>{% for item in report.executive_summary.bullets %}<li>{{ item }}</li>{% endfor %}</ul>

  <h2>Business Profile</h2>
  <p>{{ report.business_profile.body }}</p>

  <h2>Program Overview</h2>
  <p>{{ report.program_overview.body }}</p>

  <h2>Four-Pillar Score Summary</h2>
  <div class="score-grid">
    {% for score in report.four_pillar_summary %}
    <div class="score-card">
      <div>{{ score.pillar }}</div>
      <div class="score">{{ "%.0f"|format(score.score) }}</div>
      <div>{{ score.band }}</div>
    </div>
    {% endfor %}
  </div>
  <p><strong>Overall readiness score:</strong> {{ report.overall_readiness_score }}</p>

  <h2>Disruption Likelihood</h2>
  <p>{{ report.disruption_likelihood_summary }}</p>
  <table>
    <tr><th>Risk/threat</th><th>Pillar</th><th>Likelihood</th><th>Impact</th><th>Controls</th><th>Residual</th><th>Insurance relevance</th><th>Recommended mitigation</th></tr>
    {% for risk in report.risk_registry[:10] %}
    <tr><td>{{ risk.threat }}</td><td>{{ risk.pillar }}</td><td>{{ risk.likelihood }}</td><td>{{ risk.impact }}</td><td>{{ risk.controls }}</td><td>{{ risk.residual_risk_score }}</td><td>{{ risk.insurance_relevance }}</td><td>{{ risk.recommended_mitigation }}</td></tr>
    {% endfor %}
  </table>

  <h2>Loss Size and Duration</h2>
  <p>{{ report.loss_size_duration_summary }}</p>
  <h3>Critical Processes and RTOs</h3>
  <ul>{% for line in report.critical_process_lines %}<li>{{ line }}</li>{% endfor %}</ul>
  <h3>Application/Data RTO/RPO</h3>
  <ul>{% for line in report.application_lines %}<li>{{ line }}</li>{% endfor %}</ul>
  <h3>Downtime Curve</h3>
  <ul>{% for line in report.downtime_curve_lines %}<li>{{ line }}</li>{% endfor %}</ul>

  <h2>Operational Discipline</h2>
  <p>{{ report.operational_discipline_summary }}</p>
  <ul>{% for line in report.operational_discipline_evidence %}<li>{{ line }}</li>{% endfor %}</ul>

  <h2>Standards Alignment</h2>
  <table>
    <tr><th>Standard</th><th>Clause/Practice</th><th>Topic</th><th>Evidence components</th><th>Gaps / To-Be-Defined</th></tr>
    {% for item in report.standards_alignment %}
    <tr><td>{{ item.standard }}</td><td>{{ item.clause_or_practice }}</td><td>{{ item.topic }}</td><td>{{ item.evidence_components }}</td><td>{{ item.gap_or_to_be_defined }}</td></tr>
    {% endfor %}
  </table>

  <h2>Gaps and Recommendations</h2>
  <table>
    <tr><th>Missing evidence</th><th>Why carrier cares</th><th>Recommended next action</th><th>Priority</th></tr>
    {% for item in report.gaps_and_recommendations %}
    <tr><td>{{ item.missing_evidence }}</td><td>{{ item.why_carrier_cares }}</td><td>{{ item.recommended_next_action }}</td><td>{{ item.priority }}</td></tr>
    {% endfor %}
  </table>

  <h2>Premium Discount Support Narrative</h2>
  <p>{{ report.premium_discount_support_narrative }}</p>
</main>
</body>
</html>
"""
