from __future__ import annotations

from pathlib import Path

from docx import Document

from backend.schemas.report_model import StandardsAlignmentItem, StandardsContext


class StandardsContextService:
    def load_context(self, iso_path: Path | str, dri_path: Path | str) -> StandardsContext:
        iso = Path(iso_path)
        dri = Path(dri_path)
        if not iso.exists():
            raise FileNotFoundError(f"ISO 22301 document not found: {iso}")
        if not dri.exists():
            raise FileNotFoundError(f"DRI Professional Practices document not found: {dri}")

        iso_text = self._extract_docx_text(iso)
        dri_text = self._extract_docx_text(dri)
        return StandardsContext(
            iso_source_path=str(iso),
            dri_source_path=str(dri),
            iso_topics_found=self._topics_found(
                iso_text,
                [
                    "business impact analysis",
                    "risk assessment",
                    "strategies",
                    "continuity plans",
                    "communication",
                    "documented information",
                    "exercise",
                    "evaluation",
                    "improvement",
                ],
            ),
            dri_topics_found=self._topics_found(
                dri_text,
                [
                    "program management",
                    "risk assessment",
                    "business impact analysis",
                    "business continuity strategies",
                    "incident preparedness",
                    "plan development",
                    "awareness",
                    "exercise",
                    "crisis communications",
                    "external agencies",
                ],
            ),
            mappings=self._base_mappings(),
        )

    def _extract_docx_text(self, path: Path) -> str:
        document = Document(str(path))
        parts: list[str] = []
        for paragraph in document.paragraphs:
            if paragraph.text.strip():
                parts.append(paragraph.text.strip())
        for table in document.tables:
            for row in table.rows:
                for cell in row.cells:
                    if cell.text.strip():
                        parts.append(cell.text.strip())
        return "\n".join(parts).lower()

    def _topics_found(self, text: str, topics: list[str]) -> list[str]:
        found = []
        for topic in topics:
            if all(part in text for part in topic.split()):
                found.append(topic)
        return found

    def _base_mappings(self) -> list[StandardsAlignmentItem]:
        return [
            StandardsAlignmentItem(
                standard="ISO 22301",
                clause_or_practice="Clause 8.2.2",
                topic="Business impact analysis",
                evidence_components="Critical processes, process owners, RTO/RPO targets, dependency evidence.",
                alignment_summary="The evidence package maps client recovery targets and dependency evidence to BIA expectations.",
                gap_or_to_be_defined="Financial loss assumptions remain To-Be-Defined unless supplied in the Essentials JSON.",
            ),
            StandardsAlignmentItem(
                standard="ISO 22301",
                clause_or_practice="Clause 8.2.3",
                topic="Risk assessment",
                evidence_components="Threat likelihood, impact, controls, residual risk score, mitigation actions.",
                alignment_summary="The deterministic risk registry supports a carrier-facing view of disruption likelihood and impact.",
                gap_or_to_be_defined="Site-specific threat history and control test evidence should be confirmed.",
            ),
            StandardsAlignmentItem(
                standard="ISO 22301",
                clause_or_practice="Clause 8.3",
                topic="Strategies and solutions",
                evidence_components="Excel-derived workplace, IT, people, and supplier recovery strategies.",
                alignment_summary="Recovery options are used as control evidence and recommendation grounding.",
                gap_or_to_be_defined="Strategy ownership, funding approval, and exercise results may remain To-Be-Defined.",
            ),
            StandardsAlignmentItem(
                standard="ISO 22301",
                clause_or_practice="Clause 8.4",
                topic="Continuity plans and procedures",
                evidence_components="Response roles, critical process profile, application/data targets, supplier alternatives.",
                alignment_summary="The report identifies plan evidence that reduces uncertainty around restoration execution.",
                gap_or_to_be_defined="Signed plan approval and maintenance records should be attached when available.",
            ),
            StandardsAlignmentItem(
                standard="ISO 22301",
                clause_or_practice="Clauses 8.4, 9, and 10",
                topic="Communication, evaluation, and improvement",
                evidence_components="Warning/communication assumptions, exercise/testing gaps, corrective action recommendations.",
                alignment_summary="Operational discipline is summarized for underwriters as evidence of execution capability.",
                gap_or_to_be_defined="Exercise logs, after-action reports, and corrective action closure evidence are To-Be-Defined unless supplied.",
            ),
            StandardsAlignmentItem(
                standard="DRI 10 Professional Practices",
                clause_or_practice="PP1-PP3",
                topic="Program management, risk assessment, and BIA",
                evidence_components="Governance evidence, risk registry, BIA critical process profile.",
                alignment_summary="The package maps Essentials evidence to the program lifecycle used by continuity professionals.",
                gap_or_to_be_defined="Governance artifacts and executive attestation should be added before carrier submission.",
            ),
            StandardsAlignmentItem(
                standard="DRI 10 Professional Practices",
                clause_or_practice="PP4-PP6",
                topic="Strategies, incident preparedness, and plan development",
                evidence_components="Recovery strategies, response roles, plan and procedure evidence.",
                alignment_summary="The report links recovery controls to the expected restoration and response disciplines.",
                gap_or_to_be_defined="Detailed procedure documents and activation criteria should be attached when available.",
            ),
            StandardsAlignmentItem(
                standard="DRI 10 Professional Practices",
                clause_or_practice="PP7-PP10",
                topic="Awareness, exercise/testing, crisis communications, external coordination",
                evidence_components="Training gaps, exercise/maintenance gaps, supplier coordination, carrier-relevant next actions.",
                alignment_summary="The gaps and recommendations identify practical next steps that improve operational discipline.",
                gap_or_to_be_defined="Training records, tabletop results, and external-agency contact evidence are To-Be-Defined unless supplied.",
            ),
        ]
