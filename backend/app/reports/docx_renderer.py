from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_BREAK
from docx.enum.text import WD_COLOR_INDEX

from backend.app.schemas.intake import IntakeData
from backend.app.schemas.scoring import AssessmentResult


class DOCXRenderer:
    def render(self, intake: IntakeData, result: AssessmentResult, template_path: Path | None, output_path: Path) -> Path:
        if template_path and template_path.exists():
            document = Document(str(template_path))
            self._replace_highlighted_placeholders(document, intake, result)
            self._append_generated_sections(document, intake, result)
        else:
            document = Document()
            self._build_document(document, intake, result)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        document.save(str(output_path))
        return output_path

    def _append_generated_sections(self, document: Document, intake: IntakeData, result: AssessmentResult) -> None:
        document.add_page_break()
        document.add_heading("Generated Evidence Appendix", level=1)
        self._build_document(document, intake, result, include_title=False)

    def _build_document(self, document: Document, intake: IntakeData, result: AssessmentResult, include_title: bool = True) -> None:
        if include_title:
            document.add_heading("InsuraCast Evidence Package", level=0)
        document.add_paragraph(
            "This evidence package supports underwriting discussions and provides a premium discount support narrative. "
            "It is not certification and does not promise premium reduction."
        )
        document.add_heading("Request Note for Insurance Discount Discussion", level=1)
        document.add_paragraph(
            "The insured is providing this package as evidence to support underwriting discussions. "
            "The readiness score, risk registry, and standards alignment summarize the submitted continuity evidence; "
            "they are not a certification or a promised premium reduction."
        )
        document.add_heading("Executive Attestation", level=1)
        document.add_paragraph("Executive review and attestation should be completed before carrier submission. Status: To-Be-Defined.")
        document.add_heading("Business Profile", level=1)
        document.add_paragraph(self._business_profile_text(intake))
        document.add_heading("Program Overview", level=1)
        document.add_paragraph(self._program_overview_text(result))
        document.add_heading("Four-Pillar Dashboard", level=1)
        table = document.add_table(rows=1, cols=4)
        hdr = table.rows[0].cells
        hdr[0].text = "Pillar"
        hdr[1].text = "Score"
        hdr[2].text = "Band"
        hdr[3].text = "Explanation"
        for pillar in result.pillar_scores:
            row = table.add_row().cells
            row[0].text = pillar.pillar
            row[1].text = str(pillar.score)
            row[2].text = pillar.band
            row[3].text = pillar.explanation
        document.add_heading("Disruption Likelihood", level=1)
        document.add_paragraph(self._disruption_likelihood_text(result))
        document.add_heading("Loss Size and Duration", level=1)
        document.add_paragraph(self._loss_size_text(intake, result))
        document.add_heading("Operational Discipline", level=1)
        document.add_paragraph(self._operational_discipline_text(intake, result))
        document.add_heading("Underwriter Insights", level=1)
        document.add_paragraph(result.underwriting_summary)
        document.add_heading("Risk Registry", level=1)
        risk_table = document.add_table(rows=1, cols=6)
        for idx, label in enumerate(["Risk", "Pillar", "Likelihood", "Impact", "Residual", "Mitigation"]):
            risk_table.rows[0].cells[idx].text = label
        for item in result.risk_registry:
            row = risk_table.add_row().cells
            row[0].text = item.risk
            row[1].text = item.pillar
            row[2].text = str(item.likelihood)
            row[3].text = str(item.impact)
            row[4].text = str(item.residual_risk_score)
            row[5].text = item.recommended_mitigation
        document.add_heading("Standards Alignment", level=1)
        for item in result.standards_alignment:
            document.add_paragraph(f"{item['standard']} {item['clause']}: {item['alignment']}", style=None)
        document.add_heading("Gaps / To-Be-Defined", level=1)
        for gap in result.top_gaps:
            self._add_paragraph(document, gap, "List Bullet")
        document.add_heading("Recommended Next Actions", level=1)
        for rec in result.recommendations:
            self._add_paragraph(document, rec, "List Number")
        document.add_heading("Insurance Discount Support Narrative", level=1)
        document.add_paragraph(result.underwriting_summary)
        document.add_paragraph().add_run().add_break(WD_BREAK.LINE)

    def _add_paragraph(self, document: Document, text: str, style: str) -> None:
        try:
            document.add_paragraph(text, style=style)
        except KeyError:
            document.add_paragraph(text)

    def _replace_highlighted_placeholders(self, document: Document, intake: IntakeData, result: AssessmentResult) -> None:
        counters = {"process": 0, "application": 0, "curve": 0, "driver": 0, "risk": 0, "loss": 0, "discipline": 0}
        process_lines = [self._process_line(item) for item in intake.critical_processes] or ["Critical processes: To-Be-Defined."]
        application_lines = [self._application_line(item) for item in intake.applications] or ["Critical applications/data: To-Be-Defined."]
        curve_lines = self._downtime_curve_lines(intake)
        driver_lines = self._restoration_driver_lines(intake)
        risk_lines = self._risk_insight_lines(result)
        loss_lines = self._loss_insight_lines(intake, result)
        discipline_lines = self._discipline_lines(intake, result)

        paragraphs = document.paragraphs
        for index, paragraph in enumerate(paragraphs):
            if not self._paragraph_has_highlight(paragraph):
                continue
            replacement = self._replacement_for_paragraph(
                paragraphs,
                index,
                intake,
                result,
                counters,
                process_lines,
                application_lines,
                curve_lines,
                driver_lines,
                risk_lines,
                loss_lines,
                discipline_lines,
            )
            self._replace_paragraph_text(paragraph, replacement)
        self._replace_highlighted_tables(document, result)

    def _replacement_for_paragraph(
        self,
        paragraphs,
        index: int,
        intake: IntakeData,
        result: AssessmentResult,
        counters: dict[str, int],
        process_lines: list[str],
        application_lines: list[str],
        curve_lines: list[str],
        driver_lines: list[str],
        risk_lines: list[str],
        loss_lines: list[str],
        discipline_lines: list[str],
    ) -> str:
        text = paragraphs[index].text.strip().lower()
        heading = self._nearest_heading(paragraphs, index)
        subheading = self._nearest_subheading(paragraphs, index)

        if "insured:" in text or heading == "business profile":
            return self._business_profile_text(intake)
        if heading == "program overview" or text.startswith("overall,"):
            return self._program_overview_text(result)
        if "assumptions for severity" in text:
            return self._severity_assumptions_text(intake)
        if subheading == "critical processes and rtos":
            return self._next_line(process_lines, counters, "process")
        if subheading == "technology and data (rto/rpo)":
            return self._next_line(application_lines, counters, "application")
        if "downtime curve" in text:
            return self._downtime_curve_heading(intake)
        if subheading.startswith("downtime curve"):
            return self._next_line(curve_lines, counters, "curve")
        if subheading.startswith("period of restoration"):
            return self._next_line(driver_lines, counters, "driver")
        if heading == "disruption likelihood":
            return self._next_line(risk_lines, counters, "risk")
        if heading == "loss size and duration":
            return self._next_line(loss_lines, counters, "loss")
        if heading == "operational discipline":
            return self._next_line(discipline_lines, counters, "discipline")
        return "Company-specific evidence is summarized in the generated evidence appendix."

    def _replace_highlighted_tables(self, document: Document, result: AssessmentResult) -> None:
        for table in document.tables:
            headers = [cell.text.strip().lower() for cell in table.rows[0].cells]
            if "threat" in headers[0] and any("likelihood" in header for header in headers):
                table.rows[0].cells[-1].text = "Potential loss drivers"
                for row_index, row in enumerate(table.rows[1:]):
                    item = result.risk_registry[row_index] if row_index < len(result.risk_registry) else None
                    values = (
                        [
                            item.risk,
                            str(item.likelihood),
                            str(item.impact),
                            "Yes" if item.existing_control else "No",
                            str(item.residual_risk_score),
                            "; ".join(item.potential_loss_drivers),
                        ]
                        if item
                        else ["To-Be-Defined", "", "", "", "", ""]
                    )
                    for cell, value in zip(row.cells, values):
                        self._replace_cell_text(cell, value)
            else:
                for row in table.rows:
                    for cell in row.cells:
                        if any(self._paragraph_has_highlight(paragraph) for paragraph in cell.paragraphs):
                            self._replace_cell_text(cell, "See generated evidence appendix.")

    def _paragraph_has_highlight(self, paragraph) -> bool:
        return any(run.font.highlight_color in {WD_COLOR_INDEX.YELLOW, WD_COLOR_INDEX.BRIGHT_GREEN} for run in paragraph.runs)

    def _replace_paragraph_text(self, paragraph, text: str) -> None:
        if not paragraph.runs:
            paragraph.add_run(text)
            return
        paragraph.runs[0].text = text
        paragraph.runs[0].font.highlight_color = None
        for run in paragraph.runs[1:]:
            run.text = ""
            run.font.highlight_color = None

    def _replace_cell_text(self, cell, text: str) -> None:
        cell.text = text
        for paragraph in cell.paragraphs:
            for run in paragraph.runs:
                run.font.highlight_color = None

    def _nearest_heading(self, paragraphs, index: int) -> str:
        headings = {"business profile", "program overview", "disruption likelihood", "loss size and duration", "operational discipline"}
        for pos in range(index, -1, -1):
            text = paragraphs[pos].text.strip().lower()
            if text in headings:
                return text
        return ""

    def _nearest_subheading(self, paragraphs, index: int) -> str:
        for pos in range(index, -1, -1):
            text = paragraphs[pos].text.strip().lower()
            if text in {
                "critical processes and rtos",
                "technology and data (rto/rpo)",
                "downtime curve for the main bi driver: production line (rto 1 day)",
                "period of restoration drivers (what extends claims)",
            } or text.startswith("downtime curve"):
                return text
        return ""

    def _next_line(self, lines: list[str], counters: dict[str, int], key: str) -> str:
        index = counters[key]
        counters[key] += 1
        return lines[index] if index < len(lines) else "Additional detail: To-Be-Defined."

    def _business_profile_text(self, intake: IntakeData) -> str:
        location = ", ".join(part for part in [intake.profile.city, intake.profile.state] if part) or "Location To-Be-Defined"
        services = ", ".join(intake.profile.services) if intake.profile.services else "Services To-Be-Defined"
        notes = "; ".join(intake.profile.continuity_notes) if intake.profile.continuity_notes else "Continuity notes To-Be-Defined"
        return (
            f"Insured: {intake.profile.company_name}, {location}\n"
            f"Profile: {intake.profile.industry or 'Industry To-Be-Defined'}; "
            f"{intake.profile.employees_total or 'Employee count To-Be-Defined'} employees; "
            f"operating hours: {intake.profile.operating_hours or 'To-Be-Defined'}; services: {services}. "
            f"Continuity notes: {notes}."
        )

    def _program_overview_text(self, result: AssessmentResult) -> str:
        top_risks = ", ".join(item.risk for item in result.risk_registry[:3]) or "To-Be-Defined"
        return (
            f"The submitted evidence produces an overall readiness score of {result.overall_readiness_score} "
            f"({result.risk_level_label}). The current residual risk concentration is {top_risks}. "
            "The package supports underwriting discussions by pairing deterministic scoring with documented gaps and recommendations."
        )

    def _disruption_likelihood_text(self, result: AssessmentResult) -> str:
        top = result.risk_registry[0] if result.risk_registry else None
        if not top:
            return "Disruption likelihood is To-Be-Defined until a risk registry is generated."
        return (
            f"The highest-ranked scenario is {top.risk} with likelihood {top.likelihood}, impact {top.impact}, "
            f"and residual risk score {top.residual_risk_score} after existing-control adjustment."
        )

    def _loss_size_text(self, intake: IntakeData, result: AssessmentResult) -> str:
        process = intake.critical_processes[0] if intake.critical_processes else None
        if not process:
            return "Loss size and duration are To-Be-Defined because no critical processes were supplied."
        return (
            f"The shortest supplied process RTO is {self._hours_label(process.target_rto_hours)} for {process.process}. "
            "Financial severity requires revenue, margin, extra expense, and restoration-cost assumptions, which are listed as gaps if not supplied."
        )

    def _operational_discipline_text(self, intake: IntakeData, result: AssessmentResult) -> str:
        alternates = sum(1 for member in intake.team_members if member.alternate_name)
        return (
            f"Operational discipline is evidenced by {len(intake.team_members)} response contacts, "
            f"{alternates} documented alternates, {len(intake.critical_processes)} critical processes, "
            f"and {len(intake.applications)} critical applications/data records. Exercise and attestation evidence remains To-Be-Defined unless supplied."
        )

    def _severity_assumptions_text(self, intake: IntakeData) -> str:
        return (
            "Revenue, operating-day count, contribution margin, and extra-expense assumptions were not supplied in the Essentials JSON. "
            "Quantified loss-size estimates are To-Be-Defined; current severity discussion is based on process criticality and RTO evidence."
        )

    def _process_line(self, process) -> str:
        return f"{process.process}: RTO {self._hours_label(process.target_rto_hours)}; criticality {process.criticality or 'To-Be-Defined'}; owner {process.owner_role or 'To-Be-Defined'}"

    def _application_line(self, application) -> str:
        return (
            f"{application.application}: RTO {self._hours_label(application.target_rto_hours)}, "
            f"RPO {self._hours_label(application.target_rpo_hours)}; backup {application.backup or 'To-Be-Defined'}"
        )

    def _downtime_curve_heading(self, intake: IntakeData) -> str:
        process = min(
            intake.critical_processes,
            key=lambda item: item.target_rto_hours if item.target_rto_hours is not None else 999999,
            default=None,
        )
        if not process:
            return "Downtime curve for the main business interruption driver: To-Be-Defined"
        return f"Downtime curve for the main business interruption driver: {process.process} (RTO {self._hours_label(process.target_rto_hours)})"

    def _downtime_curve_lines(self, intake: IntakeData) -> list[str]:
        process = min(
            intake.critical_processes,
            key=lambda item: item.target_rto_hours if item.target_rto_hours is not None else 999999,
            default=None,
        )
        name = process.process if process else "critical operations"
        return [
            f"0-4 hours: execute response structure, safety communications, and manual workaround triage for {name}.",
            f"1 day: backlog and service disruption become material if {name} cannot operate within its target RTO.",
            "2-3 days: patient/customer communications, supplier escalation, and alternate workflows become claim-relevant drivers.",
            "5 days: quantify revenue, extra expense, contractual, compliance, and reputation impacts; financial assumptions are To-Be-Defined.",
        ]

    def _restoration_driver_lines(self, intake: IntakeData) -> list[str]:
        equipment = ", ".join(item.equipment for item in intake.equipment[:3]) or "critical equipment To-Be-Defined"
        suppliers = ", ".join(item.supplier for item in intake.suppliers[:3]) or "key suppliers To-Be-Defined"
        apps = ", ".join(item.application for item in intake.applications[:3]) or "critical applications To-Be-Defined"
        return [
            f"Technology restoration and access dependencies: {apps}.",
            f"Facility and equipment dependencies: {equipment}.",
            f"Supplier or third-party restoration dependencies: {suppliers}.",
            "Executive approval, communications cadence, and restore-test evidence should be confirmed before carrier submission.",
        ]

    def _risk_insight_lines(self, result: AssessmentResult) -> list[str]:
        lines = []
        for item in result.risk_registry[:3]:
            lines.append(
                f"{item.risk} is a leading residual risk for the {item.pillar} pillar; potential loss drivers include {', '.join(item.potential_loss_drivers)}."
            )
        lines.append("Additional scenario likelihood assumptions should be validated with site-specific threat history and control evidence.")
        return lines

    def _loss_insight_lines(self, intake: IntakeData, result: AssessmentResult) -> list[str]:
        return [
            self._loss_size_text(intake, result),
            "For covered events, the most likely claim drivers are extended downtime, extra expense, manual workaround constraints, and supplier or technology dependencies.",
        ]

    def _discipline_lines(self, intake: IntakeData, result: AssessmentResult) -> list[str]:
        return [
            self._operational_discipline_text(intake, result),
            "Operational discipline improves when incident roles, alternates, crisis communications, tabletop exercises, and corrective action tracking are documented and maintained.",
        ]

    def _hours_label(self, hours: float | None) -> str:
        if hours is None:
            return "To-Be-Defined"
        if hours == 0:
            return "immediate"
        if hours < 24:
            return f"{hours:g} hours"
        days = hours / 24
        if days < 7:
            return f"{days:g} days"
        weeks = days / 7
        return f"{weeks:g} weeks"
