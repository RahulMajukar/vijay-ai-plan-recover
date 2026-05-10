from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re
from typing import Any

from openpyxl import load_workbook

from backend.app.schemas.intake import IntakeData
from backend.app.schemas.scoring import AssessmentResult, PillarScore, ProcessScore, RiskRegistryItem
from backend.app.scoring.pillar_mapping import INSURANCE_LINE_BY_PILLAR, infer_pillar
from backend.app.scoring.score_model import (
    average,
    band_for_score,
    control_maturity,
    normalize_impact,
    parse_hours,
    readiness_from_components,
    residual_risk,
    risk_level,
    rto_urgency_score,
)


class ScoringService:
    def load_bcp_options(self, path: Path | None) -> list[dict[str, Any]]:
        if not path or not path.exists():
            return []
        workbook = load_workbook(path, data_only=True)
        rows: list[dict[str, Any]] = []
        for sheet in workbook.worksheets:
            values = list(sheet.iter_rows(values_only=True))
            if not values:
                continue
            headers = [str(cell).strip() if cell is not None else "" for cell in values[0]]
            for row in values[1:]:
                record = {headers[i]: row[i] for i in range(min(len(headers), len(row))) if headers[i]}
                if any(record.values()):
                    record["_sheet"] = sheet.title
                    record["_normalized"] = {
                        self._normalize_key(key): value
                        for key, value in record.items()
                        if not key.startswith("_")
                    }
                    rows.append(record)
        return rows

    def score(self, intake: IntakeData, bcp_options: list[dict[str, Any]]) -> AssessmentResult:
        process_scores = self._score_processes(intake, bcp_options)
        pillar_scores = self._score_pillars(intake, process_scores)
        risk_registry = self._build_risk_registry(intake, pillar_scores)
        overall = round(average([score.score for score in pillar_scores]), 2)
        top_gaps = self._top_gaps(intake, pillar_scores)
        recommendations = self._recommendations(top_gaps, pillar_scores)
        standards_alignment = self._standards_alignment()
        underwriting_summary = self._underwriting_summary(intake.profile.company_name, overall, pillar_scores)
        return AssessmentResult(
            assessment_id=intake.assessment_id,
            company_id=intake.company_id,
            company_name=intake.profile.company_name,
            overall_readiness_score=overall,
            risk_level_label=risk_level(overall),
            pillar_scores=pillar_scores,
            process_scores=process_scores,
            risk_registry=risk_registry,
            top_gaps=top_gaps,
            recommendations=recommendations,
            standards_alignment=standards_alignment,
            underwriting_summary=underwriting_summary,
        )

    def _score_processes(self, intake: IntakeData, bcp_options: list[dict[str, Any]]) -> list[ProcessScore]:
        scores: list[ProcessScore] = []
        for process in intake.critical_processes:
            option = self._best_process_option(process, bcp_options)
            pillar = infer_pillar(f"{process.category} {process.process} {self._option_value(option, 'Department')}")
            impact = max(
                normalize_impact(self._option_value(option, "Financial Impact")),
                normalize_impact(self._option_value(option, "Operational Impact")),
                normalize_impact(self._option_value(option, "Reputation Impact")),
                normalize_impact(process.criticality),
            )
            strategy_text = " ".join(
                str(self._option_value(option, key) or "")
                for key in [
                    "Recovery Strategy for Loss of Workplace",
                    "Recovery Strategy for Loss of Information Technology",
                    "Recovery Strategy for Loss of People",
                    "Recovery Strategy for Loss of Critical Third Party / Supplier",
                ]
            )
            if not strategy_text.strip():
                strategy_text = f"{process.owner_role or ''} {process.criticality or ''}"
            maturity = control_maturity(strategy_text)
            option_rto = parse_hours(self._option_value(option, "Recovery Time Objective"))
            urgency = rto_urgency_score(process.target_rto_hours if process.target_rto_hours is not None else option_rto)
            gap_count = 1 if process.target_rto_hours is None else 0
            readiness = readiness_from_components(impact, urgency, maturity, gap_count)
            risk = residual_risk(likelihood=3 if urgency >= 90 else 2, impact=impact, maturity=maturity)
            scores.append(
                ProcessScore(
                    process=process.process,
                    pillar=pillar,
                    readiness_score=readiness,
                    residual_risk=risk,
                    rto_urgency=urgency,
                    control_maturity=maturity,
                    explanation=f"{process.process} scored {readiness} based on impact {impact}, RTO urgency {urgency}, and control maturity {maturity}.",
                )
            )
        return scores

    def _best_process_option(self, process, bcp_options: list[dict[str, Any]]) -> dict[str, Any]:
        if not bcp_options:
            return {}
        process_terms = self._tokens(f"{process.category or ''} {process.process}")
        exact_name = process.process.strip().lower()
        best_score = -1
        best_option: dict[str, Any] = {}
        for option in bcp_options:
            option_name = str(self._option_value(option, "Critical process") or "").strip().lower()
            if option_name == exact_name:
                return option
            option_terms = self._tokens(
                " ".join(
                    str(self._option_value(option, key) or "")
                    for key in ["Department", "Critical process", "Short Description"]
                )
            )
            overlap = len(process_terms & option_terms)
            if process.category and str(self._option_value(option, "Department") or "").lower() in process.category.lower():
                overlap += 2
            if overlap > best_score:
                best_score = overlap
                best_option = option
        return best_option if best_score > 0 else {}

    def _option_value(self, option: dict[str, Any], key: str) -> Any:
        if not option:
            return None
        if key in option:
            return option[key]
        normalized = option.get("_normalized", {})
        return normalized.get(self._normalize_key(key))

    def _normalize_key(self, key: str) -> str:
        return re.sub(r"[^a-z0-9]+", "", key.lower())

    def _tokens(self, text: str) -> set[str]:
        stop = {"and", "the", "for", "with", "from", "during", "critical", "process"}
        return {token for token in re.findall(r"[a-z0-9]+", text.lower()) if len(token) > 2 and token not in stop}

    def _score_pillars(self, intake: IntakeData, process_scores: list[ProcessScore]) -> list[PillarScore]:
        grouped: dict[str, list[float]] = defaultdict(list)
        for score in process_scores:
            grouped[score.pillar].append(score.readiness_score)

        business_controls = average(grouped["Business"], 65)
        facility_controls = average(grouped["Facility"], 65)
        employee_controls = average(grouped["Employee"], 65)
        cyber_controls = average(grouped["Cyber"], 65)

        supplier_bonus = 8 if any(s.backup_supplier for s in intake.suppliers) else -8
        equipment_bonus = average([control_maturity(e.redundancy) for e in intake.equipment], 55) - 60
        alternate_bonus = 10 if all(member.alternate_name for member in intake.team_members[:3]) else -10
        backup_bonus = average([control_maturity(app.backup) for app in intake.applications], 50) - 55

        pillar_values = {
            "Business": business_controls + supplier_bonus,
            "Facility": facility_controls + equipment_bonus,
            "Employee": employee_controls + alternate_bonus,
            "Cyber": cyber_controls + backup_bonus,
        }
        required_counts = {
            "Business": len(intake.critical_processes),
            "Facility": len(intake.equipment),
            "Employee": len(intake.team_members),
            "Cyber": len(intake.applications),
        }

        results: list[PillarScore] = []
        for pillar, raw in pillar_values.items():
            gaps = []
            if required_counts[pillar] == 0:
                gaps.append(f"{pillar} evidence was not supplied.")
            if pillar == "Cyber" and any(not app.backup for app in intake.applications):
                gaps.append("One or more critical applications lacks backup evidence.")
            if pillar == "Employee" and any(not m.alternate_name for m in intake.team_members):
                gaps.append("One or more incident roles lacks an alternate.")
            if pillar == "Facility" and any(not e.redundancy for e in intake.equipment):
                gaps.append("One or more critical equipment items lacks redundancy evidence.")
            score = max(0, min(100, round(raw - min(len(gaps) * 5, 20), 2)))
            line = INSURANCE_LINE_BY_PILLAR.get(pillar, "Business Interruption")
            results.append(
                PillarScore(
                    pillar=pillar,
                    score=score,
                    band=band_for_score(score),
                    explanation=f"{pillar} readiness is {score}. This supports {line} underwriting discussions when paired with documented controls and gap remediation.",
                    drivers=[f"{pillar} process/control evidence", f"{line} insurance relevance"],
                    gaps=gaps,
                )
            )
        return results

    def _build_risk_registry(self, intake: IntakeData, pillar_scores: list[PillarScore]) -> list[RiskRegistryItem]:
        registry: list[RiskRegistryItem] = []
        for pillar in pillar_scores:
            impact = 3 if pillar.score < 75 else 2
            likelihood = 4 if pillar.score < 60 else 3 if pillar.score < 80 else 2
            maturity = pillar.score
            registry.append(
                RiskRegistryItem(
                    risk=f"{pillar.pillar} continuity disruption",
                    pillar=pillar.pillar,
                    likelihood=likelihood,
                    impact=impact,
                    existing_control=pillar.score >= 60,
                    residual_risk_score=residual_risk(likelihood, impact, maturity),
                    potential_loss_drivers=[
                        "extended downtime",
                        "manual workaround constraints",
                        "supplier or technology dependency",
                    ],
                    recommended_mitigation=self._mitigation_for(pillar.pillar),
                    insurance_relevance=f"Relevant to {INSURANCE_LINE_BY_PILLAR.get(pillar.pillar, 'Business Interruption')} underwriting confidence.",
                )
            )
        for supplier in intake.suppliers[:3]:
            maturity = control_maturity(supplier.backup_supplier)
            registry.append(
                RiskRegistryItem(
                    risk=f"Supplier disruption: {supplier.supplier}",
                    pillar="Business",
                    likelihood=3,
                    impact=normalize_impact(supplier.criticality or supplier.disruption_impact),
                    existing_control=bool(supplier.backup_supplier),
                    residual_risk_score=residual_risk(3, normalize_impact(supplier.criticality), maturity),
                    potential_loss_drivers=[supplier.service_or_product or "critical supplier dependency"],
                    recommended_mitigation="Document backup supplier, escalation contacts, and restoration commitments.",
                    insurance_relevance="Supports Business Interruption and contingent business interruption underwriting discussions.",
                )
            )
        return sorted(registry, key=lambda item: item.residual_risk_score, reverse=True)

    def _mitigation_for(self, pillar: str) -> str:
        return {
            "Business": "Document process-level recovery procedures, manual workarounds, and supplier alternatives.",
            "Facility": "Validate alternate workplace, utility dependency controls, and equipment redundancy.",
            "Employee": "Confirm incident roles, alternates, notification procedures, and exercise evidence.",
            "Cyber": "Document backup frequency, restore testing, RTO/RPO alignment, and cyber outage workflow.",
        }.get(pillar, "Document and test controls.")

    def _top_gaps(self, intake: IntakeData, pillar_scores: list[PillarScore]) -> list[str]:
        gaps = list(intake.source_gaps)
        for pillar in pillar_scores:
            gaps.extend(pillar.gaps)
        if not intake.critical_processes:
            gaps.append("Critical processes were not supplied.")
        if not intake.applications:
            gaps.append("Critical applications/data were not supplied.")
        if not intake.suppliers:
            gaps.append("Key suppliers were not supplied.")
        if not gaps:
            gaps.append("Exercise/testing evidence and executive attestation should be confirmed before carrier submission.")
        return list(dict.fromkeys(gaps))[:8]

    def _recommendations(self, gaps: list[str], pillar_scores: list[PillarScore]) -> list[str]:
        recs = [self._mitigation_for(score.pillar) for score in sorted(pillar_scores, key=lambda p: p.score)[:3]]
        recs.extend([f"Resolve gap: {gap}" for gap in gaps[:3]])
        return list(dict.fromkeys(recs))

    def _standards_alignment(self) -> list[dict[str, str]]:
        return [
            {
                "standard": "ISO 22301",
                "clause": "8.4.1",
                "alignment": "Business continuity plans and procedures should be documented, actionable, and maintained.",
            },
            {
                "standard": "ISO 22301",
                "clause": "8.4.2",
                "alignment": "Response structure, roles, warning, communication, activation, and documented information should be clear.",
            },
            {
                "standard": "DRI Professional Practices",
                "clause": "Program lifecycle",
                "alignment": "Risk assessment, BIA, strategy, response, plan development, awareness, exercise/testing, and crisis communications should be evidenced.",
            },
        ]

    def _underwriting_summary(self, company_name: str, overall: float, pillars: list[PillarScore]) -> str:
        by_name = {p.pillar: p for p in pillars}
        return (
            f"{company_name} has an overall readiness score of {overall}. "
            "The results support underwriting discussions and provide a premium discount support narrative, with no promise of premium reduction. "
            f"A high Facility Score supports Property Insurance premium reduction narrative when controls are documented; current score: {by_name['Facility'].score}. "
            f"A high Employee Score supports Workers' Compensation premium reduction narrative when role coverage, safety, and communications are evidenced; current score: {by_name['Employee'].score}. "
            f"Business ({by_name['Business'].score}) and Cyber ({by_name['Cyber'].score}) scores strengthen overall risk posture and carrier confidence."
        )
