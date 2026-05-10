from __future__ import annotations

import json
from pathlib import Path

from docx import Document
from docx.enum.text import WD_COLOR_INDEX

from backend.schemas.report_model import YellowHighlightInventory, YellowHighlightItem


HIGHLIGHT_COLORS = {WD_COLOR_INDEX.YELLOW, WD_COLOR_INDEX.BRIGHT_GREEN}


class ReportTemplateScanner:
    def scan(self, template_path: Path | str) -> YellowHighlightInventory:
        path = Path(template_path)
        if not path.exists():
            raise FileNotFoundError(f"Report template not found: {path}")
        document = Document(str(path))
        items: list[YellowHighlightItem] = []

        for paragraph_index, paragraph in enumerate(document.paragraphs):
            run_indices = [
                run_index
                for run_index, run in enumerate(paragraph.runs)
                if run.font.highlight_color in HIGHLIGHT_COLORS and run.text
            ]
            if not run_indices:
                continue
            highlighted = "".join(paragraph.runs[index].text for index in run_indices).strip()
            if not highlighted:
                continue
            section_name = self._nearest_section(document.paragraphs, paragraph_index)
            replacement_type, source_data, generation_method = self._replacement_metadata(section_name, paragraph.text, highlighted)
            items.append(
                YellowHighlightItem(
                    section_name=section_name,
                    location_type="paragraph",
                    location=f"paragraph[{paragraph_index}]",
                    paragraph_index=paragraph_index,
                    run_indices=run_indices,
                    existing_highlighted_text=highlighted,
                    replacement_type=replacement_type,
                    source_data_needed=source_data,
                    generation_method=generation_method,
                )
            )

        for table_index, table in enumerate(document.tables):
            section_name = self._table_section_name(table)
            for row_index, row in enumerate(table.rows):
                for column_index, cell in enumerate(row.cells):
                    run_indices: list[int] = []
                    highlighted_parts: list[str] = []
                    run_counter = 0
                    for paragraph in cell.paragraphs:
                        for run in paragraph.runs:
                            if run.font.highlight_color in HIGHLIGHT_COLORS and run.text:
                                run_indices.append(run_counter)
                                highlighted_parts.append(run.text)
                            run_counter += 1
                    highlighted = "".join(highlighted_parts).strip()
                    if not highlighted:
                        continue
                    replacement_type, source_data, generation_method = self._replacement_metadata(section_name, cell.text, highlighted)
                    items.append(
                        YellowHighlightItem(
                            section_name=section_name,
                            location_type="table_cell",
                            location=f"table[{table_index}].row[{row_index}].cell[{column_index}]",
                            table_index=table_index,
                            row_index=row_index,
                            column_index=column_index,
                            run_indices=run_indices,
                            existing_highlighted_text=highlighted,
                            replacement_type=replacement_type,
                            source_data_needed=source_data,
                            generation_method=generation_method,
                        )
                    )

        return YellowHighlightInventory(template_path=str(path), item_count=len(items), items=items)

    def write_inventory(self, inventory: YellowHighlightInventory, output_path: Path | str) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(inventory.model_dump(), indent=2), encoding="utf-8")
        return path

    def _nearest_section(self, paragraphs, index: int) -> str:
        known = {
            "introduction",
            "executive summary",
            "evidence package",
            "business profile",
            "program overview",
            "disruption likelihood",
            "loss size and duration",
            "operational discipline",
            "standards alignment",
        }
        last_heading = "Template Body"
        for pos in range(index, -1, -1):
            text = paragraphs[pos].text.strip()
            if not text:
                continue
            lower = text.lower()
            style_name = paragraphs[pos].style.name.lower() if paragraphs[pos].style else ""
            if lower in known:
                return text
            if style_name.startswith("heading"):
                return text
            if lower in {"business profile", "program overview", "underwriter insights"}:
                return text
            if last_heading == "Template Body":
                last_heading = text[:80]
        return last_heading

    def _table_section_name(self, table) -> str:
        if not table.rows:
            return "Template Table"
        headers = [cell.text.strip().lower() for cell in table.rows[0].cells]
        joined = " ".join(headers)
        if "threat" in joined and "likelihood" in joined:
            return "Disruption Likelihood"
        if "iso 22301" in joined or "dri" in joined:
            return "Standards Alignment"
        return "Template Table"

    def _replacement_metadata(self, section_name: str, full_text: str, highlighted_text: str) -> tuple[str, list[str], str]:
        text = f"{section_name} {full_text} {highlighted_text}".lower()
        if "insured" in text or "business profile" in text:
            return (
                "business_profile",
                ["Essentials JSON company profile", "Essentials JSON location", "Essentials JSON services"],
                "Deterministic profile paragraph from selected client JSON.",
            )
        if "program overview" in text or "overall" in text:
            return (
                "program_overview",
                ["Scoring summary", "Risk registry", "Essentials JSON evidence inventory"],
                "Deterministic report-agent narrative based on scored evidence.",
            )
        if "threat" in text or "likelihood" in text or "risk score" in text:
            return (
                "risk_registry_table",
                ["Deterministic scoring output", "Essentials JSON dependencies", "Excel recovery strategies"],
                "Populate from calculated risk registry; numeric values are not LLM-generated.",
            )
        if "critical processes" in text or "rto" in text or "bia" in text:
            return (
                "critical_process_or_recovery_target",
                ["Essentials JSON critical processes", "Essentials JSON application RTO/RPO", "Excel BCP options"],
                "Deterministic line-item replacement from process and application recovery targets.",
            )
        if "downtime" in text or "restoration" in text or "loss size" in text:
            return (
                "loss_size_duration_narrative",
                ["Essentials JSON RTO/RPO", "Risk registry", "Excel recovery strategies"],
                "Deterministic narrative using RTO, RPO, dependency, and residual-risk evidence.",
            )
        if "operational discipline" in text or "governance" in text or "exercise" in text:
            return (
                "operational_discipline_narrative",
                ["Essentials JSON key contacts", "Standards context", "Gaps / To-Be-Defined"],
                "Deterministic narrative, with missing evidence called out as To-Be-Defined.",
            )
        return (
            "carrier_facing_narrative",
            ["Essentials JSON", "Scoring output", "ISO 22301 context", "DRI Professional Practices context"],
            "Report-agent generated narrative constrained to supplied evidence and deterministic scores.",
        )
