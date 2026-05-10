from __future__ import annotations

import re
from statistics import mean
from typing import Iterable

from backend.schemas.report_model import (
    BCPOption,
    EssentialsData,
    GapRecommendation,
    InsuranceRelevanceItem,
    PILLARS,
    PillarScore,
    ProcessScoringResult,
    RiskRegistryItem,
    ScoringSummary,
)
from backend.services.input_parser import clean_text, hours_label, parse_hours


INSURANCE_LINE_BY_PILLAR = {
    "Business": "Business Interruption and Contingent Business Interruption",
    "Facility": "Property and Business Interruption",
    "Employee": "Workers Compensation and operational resilience review",
    "Cyber": "Cyber and technology outage underwriting",
}


class ScoringService:
    def score(self, essentials: EssentialsData, bcp_options: list[BCPOption]) -> tuple[ScoringSummary, list[RiskRegistryItem]]:
        process_scores = self._score_processes(essentials, bcp_options)
        pillar_scores = self._score_pillars(essentials, bcp_options, process_scores)
        risk_registry = self._build_risk_registry(essentials, process_scores, pillar_scores)
        gap_recommendations = self._gap_recommendations(essentials, pillar_scores)
        insurance_relevance = self._insurance_relevance(pillar_scores)
        scores = {score.pillar: score.score for score in pillar_scores}
        overall = round(mean(scores.values()), 2) if scores else 0
        scores["Overall"] = overall
        summary = ScoringSummary(
            company_name=essentials.profile.company_name,
            overall_readiness_score=overall,
            overall_band=band_for_score(overall),
            scores=scores,
            pillar_scores=pillar_scores,
            process_scores=process_scores,
            risk_registry=risk_registry,
            top_risks=risk_registry[:5],
            top_gaps=gap_recommendations[:8],
            insurance_relevance=insurance_relevance,
        )
        return summary, risk_registry

    def _score_processes(self, essentials: EssentialsData, bcp_options: list[BCPOption]) -> list[ProcessScoringResult]:
        scores: list[ProcessScoringResult] = []
        for process in essentials.critical_processes:
            option = self._best_option(f"{process.category or ''} {process.process}", bcp_options)
            impact = max(
                self._criticality_impact(process.criticality),
                self._impact_score(option.financial_impact if option else None),
                self._impact_score(option.compliance_regulatory_impact if option else None),
                self._impact_score(option.employee_health_safety_impact if option else None),
                self._impact_score(option.operational_impact if option else None),
                self._impact_score(option.reputation_impact if option else None),
            )
            rto_hours = process.target_rto_hours
            if rto_hours is None and option:
                rto_hours = parse_hours(option.recovery_time_objective)
            urgency = rto_urgency(rto_hours)
            maturity_label, control_factor, control_score = self._process_control_maturity(process, option)
            gap_penalty = 0
            if process.target_rto_hours is None:
                gap_penalty += 5
            if not option:
                gap_penalty += 5
            residual = threat_risk_score(urgency, impact, control_factor)
            readiness = clamp(100 - residual + self._control_bonus(maturity_label) - gap_penalty)
            matched = option.critical_process if option else None
            scores.append(
                ProcessScoringResult(
                    process=process.process,
                    pillar=self._infer_pillar(f"{process.category or ''} {process.process} {matched or ''}"),
                    impact_score=impact,
                    rto_urgency=urgency,
                    control_maturity=maturity_label,
                    control_factor=control_factor,
                    residual_risk_score=residual,
                    readiness_score=readiness,
                    matched_excel_process=matched,
                    explanation=(
                        f"{process.process} uses impact {impact}, RTO urgency {urgency}, "
                        f"and {maturity_label.lower()} recovery-strategy maturity. Numeric scoring is deterministic."
                    ),
                )
            )
        return scores

    def _score_pillars(
        self,
        essentials: EssentialsData,
        bcp_options: list[BCPOption],
        process_scores: list[ProcessScoringResult],
    ) -> list[PillarScore]:
        process_avg = self._average([score.readiness_score for score in process_scores], default=65)
        supplier_score = self._supplier_control_score(essentials)
        equipment_score = self._equipment_control_score(essentials)
        team_score = self._team_control_score(essentials)
        app_score = self._application_control_score(essentials)
        workplace_strategy = self._average([self._strategy_component_score(option.strategy_workplace) for option in bcp_options], default=65)
        people_strategy = self._average([self._strategy_component_score(option.strategy_people) for option in bcp_options], default=65)
        it_strategy = self._average([self._strategy_component_score(option.strategy_information_technology) for option in bcp_options], default=65)

        raw_scores = {
            "Business": (process_avg * 0.65) + (supplier_score * 0.25) + (self._strategy_component_score_from_options(bcp_options) * 0.10),
            "Facility": (equipment_score * 0.50) + (workplace_strategy * 0.30) + (process_avg * 0.20),
            "Employee": (team_score * 0.55) + (people_strategy * 0.30) + (process_avg * 0.15),
            "Cyber": (app_score * 0.55) + (it_strategy * 0.30) + (process_avg * 0.15),
        }

        result: list[PillarScore] = []
        for pillar in PILLARS:
            gaps = self._pillar_gaps(pillar, essentials, bcp_options)
            score = clamp(raw_scores[pillar] - min(len(gaps) * 4, 20))
            insurance_line = INSURANCE_LINE_BY_PILLAR[pillar]
            result.append(
                PillarScore(
                    pillar=pillar,
                    score=score,
                    band=band_for_score(score),
                    explanation=(
                        f"{pillar} risk posture is scored at {score}. This supports underwriting discussions "
                        f"when paired with the evidence package and documented next actions."
                    ),
                    drivers=self._pillar_drivers(pillar),
                    gaps=gaps,
                    insurance_line=insurance_line,
                    why_carrier_cares=self._why_carrier_cares(pillar),
                    evidence_generated=self._evidence_generated(pillar, essentials),
                    next_action=self._next_action(pillar),
                )
            )
        return result

    def _build_risk_registry(
        self,
        essentials: EssentialsData,
        process_scores: list[ProcessScoringResult],
        pillar_scores: list[PillarScore],
    ) -> list[RiskRegistryItem]:
        risks: list[RiskRegistryItem] = []
        for process_score in sorted(process_scores, key=lambda item: item.residual_risk_score, reverse=True)[:8]:
            process = next((item for item in essentials.critical_processes if item.process == process_score.process), None)
            control_exists = process_score.control_maturity != "Weak"
            risks.append(
                RiskRegistryItem(
                    risk=f"Critical process disruption: {process_score.process}",
                    threat=f"Critical process disruption: {process_score.process}",
                    pillar=process_score.pillar,
                    likelihood=process_score.rto_urgency,
                    impact=process_score.impact_score,
                    controls=self._control_status(process_score.control_maturity),
                    control_exists=control_exists,
                    control_factor=process_score.control_factor,
                    residual_risk_score=process_score.residual_risk_score,
                    potential_loss_drivers=[
                        f"RTO {hours_label(process.target_rto_hours if process else None)}",
                        "extended downtime",
                        "manual workaround constraints",
                    ],
                    underwriter_insight=self._process_underwriter_insight(process_score, process),
                    insurance_relevance=f"Relevant to carrier confidence for {INSURANCE_LINE_BY_PILLAR.get(process_score.pillar, 'Business Interruption')}.",
                    recommended_mitigation=self._next_action(process_score.pillar),
                )
            )

        for equipment in essentials.equipment[:5]:
            label, factor, _score = self._text_control_maturity(equipment.redundancy)
            impact = 4 if equipment.target_rto_hours is not None and equipment.target_rto_hours <= 8 else 3
            likelihood = rto_urgency(equipment.target_rto_hours)
            risks.append(
                RiskRegistryItem(
                    risk=f"Facility/equipment outage: {equipment.equipment}",
                    threat=f"Facility/equipment outage: {equipment.equipment}",
                    pillar="Facility",
                    likelihood=likelihood,
                    impact=impact,
                    controls=self._control_status(label),
                    control_exists=label != "Weak",
                    control_factor=factor,
                    residual_risk_score=threat_risk_score(likelihood, impact, factor),
                    potential_loss_drivers=[equipment.location or "facility dependency", equipment.redundancy or "redundancy To-Be-Defined"],
                    underwriter_insight=(
                        f"Carrier interpretation: {equipment.equipment} affects property and business interruption severity because "
                        f"the supplied RTO is {hours_label(equipment.target_rto_hours)} and redundancy evidence is "
                        f"{equipment.redundancy or 'To-Be-Defined'}. Grounding: ISO 22301 strategies and solutions, DRI PP4, and facility dependency review."
                    ),
                    insurance_relevance=f"Relevant to {INSURANCE_LINE_BY_PILLAR['Facility']} discussions.",
                    recommended_mitigation=self._next_action("Facility"),
                )
            )

        for supplier in essentials.suppliers[:5]:
            label, factor, _score = self._text_control_maturity(supplier.backup_supplier)
            impact = self._criticality_impact(supplier.criticality)
            risks.append(
                RiskRegistryItem(
                    risk=f"Supplier disruption: {supplier.supplier}",
                    threat=f"Supplier disruption: {supplier.supplier}",
                    pillar="Business",
                    likelihood=3 if label != "Weak" else 4,
                    impact=impact,
                    controls=self._control_status(label) if supplier.backup_supplier else "To-Be-Defined",
                    control_exists=bool(supplier.backup_supplier),
                    control_factor=factor,
                    residual_risk_score=threat_risk_score(3 if label != "Weak" else 4, impact, factor),
                    potential_loss_drivers=[supplier.service_or_product or "critical supplier dependency", supplier.disruption_impact or "service interruption"],
                    underwriter_insight=(
                        f"Carrier interpretation: {supplier.supplier} is relevant to contingent interruption because the supplied impact is "
                        f"{supplier.disruption_impact or 'To-Be-Defined'} and the alternate is {supplier.backup_supplier or 'To-Be-Defined'}. "
                        "Grounding: ISO 22301 dependency analysis and DRI PP4 external-resource coordination."
                    ),
                    insurance_relevance=f"Relevant to {INSURANCE_LINE_BY_PILLAR['Business']} discussions.",
                    recommended_mitigation="Document backup supplier, escalation contacts, service commitments, and manual diversion steps.",
                )
            )

        for app in essentials.applications[:5]:
            label, factor, _score = self._text_control_maturity(app.backup)
            urgency = rto_urgency(app.target_rto_hours)
            impact = 5 if urgency >= 4 else 4
            risks.append(
                RiskRegistryItem(
                    risk=f"Application/data outage: {app.application}",
                    threat=f"Application/data outage: {app.application}",
                    pillar="Cyber",
                    likelihood=urgency,
                    impact=impact,
                    controls=self._control_status(label) if app.backup else "To-Be-Defined",
                    control_exists=bool(app.backup),
                    control_factor=factor,
                    residual_risk_score=threat_risk_score(urgency, impact, factor),
                    potential_loss_drivers=[
                        f"RTO {hours_label(app.target_rto_hours)}",
                        f"RPO {hours_label(app.target_rpo_hours)}",
                        ", ".join(app.dependencies[:3]) or "technology dependency",
                    ],
                    underwriter_insight=(
                        f"Carrier interpretation: {app.application} affects cyber outage and business interruption duration because the supplied targets are "
                        f"RTO {hours_label(app.target_rto_hours)} and RPO {hours_label(app.target_rpo_hours)}, with backup evidence "
                        f"{app.backup or 'To-Be-Defined'}. Grounding: ISO 22301 BIA/RTO/RPO expectations and DRI PP3-PP4 recovery strategy practices."
                    ),
                    insurance_relevance=f"Relevant to {INSURANCE_LINE_BY_PILLAR['Cyber']} discussions.",
                    recommended_mitigation=self._next_action("Cyber"),
                )
            )

        if essentials.team_members:
            alternate_ratio = sum(1 for member in essentials.team_members if member.alternate_name) / len(essentials.team_members)
            label = "Strong" if alternate_ratio >= 0.9 else "Partial" if alternate_ratio >= 0.5 else "Weak"
            factor = {"Strong": 0.6, "Partial": 0.8, "Weak": 1.0}[label]
            risks.append(
                RiskRegistryItem(
                    risk="Incident role coverage gap",
                    threat="Incident role coverage gap",
                    pillar="Employee",
                    likelihood=2 if label == "Strong" else 3 if label == "Partial" else 4,
                    impact=3,
                    controls=self._control_status(label),
                    control_exists=label != "Weak",
                    control_factor=factor,
                    residual_risk_score=threat_risk_score(2 if label == "Strong" else 3 if label == "Partial" else 4, 3, factor),
                    potential_loss_drivers=["decision delay", "communications delay", "single-person dependency"],
                    underwriter_insight=(
                        "Carrier interpretation: documented alternates reduce decision delay during a disruption; crisis authority and exercise evidence "
                        "remain important supporting artifacts. Grounding: ISO 22301 response structure and DRI PP5/PP7/PP8."
                    ),
                    insurance_relevance=f"Relevant to {INSURANCE_LINE_BY_PILLAR['Employee']} discussions.",
                    recommended_mitigation=self._next_action("Employee"),
                )
            )

        if not risks:
            lowest = min(pillar_scores, key=lambda item: item.score)
            risks.append(
                RiskRegistryItem(
                    risk=f"{lowest.pillar} evidence gap",
                    threat=f"{lowest.pillar} evidence gap",
                    pillar=lowest.pillar,
                    likelihood=3,
                    impact=3,
                    controls="To-Be-Defined",
                    control_exists=False,
                    control_factor=1.0,
                    residual_risk_score=36,
                    potential_loss_drivers=["missing evidence", "underwriting uncertainty"],
                    underwriter_insight=(
                        "Carrier interpretation: missing continuity evidence increases underwriting uncertainty even when no loss event has occurred. "
                        "Grounding: ISO 22301 documented information and DRI program management evidence expectations."
                    ),
                    insurance_relevance=f"Relevant to {lowest.insurance_line}.",
                    recommended_mitigation=lowest.next_action,
                )
            )
        return sorted(risks, key=lambda item: item.residual_risk_score, reverse=True)

    def _gap_recommendations(self, essentials: EssentialsData, pillar_scores: list[PillarScore]) -> list[GapRecommendation]:
        gaps = list(essentials.source_gaps)
        for pillar in pillar_scores:
            gaps.extend(pillar.gaps)
        gaps.extend(
            [
                "Exercise/testing evidence is To-Be-Defined unless a tabletop or restore test record is supplied.",
                "Executive attestation and plan approval are To-Be-Defined unless signed evidence is supplied.",
                "Revenue, margin, extra expense, and restoration-cost assumptions are To-Be-Defined unless financial inputs are supplied.",
            ]
        )
        recommendations: list[GapRecommendation] = []
        for gap in list(dict.fromkeys(gaps)):
            pillar = self._gap_pillar(gap)
            recommendations.append(
                GapRecommendation(
                    missing_evidence=gap,
                    why_carrier_cares=self._why_carrier_cares(pillar or "Business"),
                    recommended_next_action=self._gap_next_action(gap, pillar),
                    priority="High" if any(word in gap.lower() for word in ["critical", "rto", "rpo", "backup", "supplier"]) else "Medium",
                    pillar=pillar,
                )
            )
        return recommendations

    def _insurance_relevance(self, pillar_scores: list[PillarScore]) -> list[InsuranceRelevanceItem]:
        return [
            InsuranceRelevanceItem(
                pillar=score.pillar,
                score=score.score,
                insurance_line=score.insurance_line,
                why_carrier_cares=score.why_carrier_cares,
                evidence_generated=score.evidence_generated,
                gap_next_action=score.next_action,
            )
            for score in pillar_scores
        ]

    def _best_option(self, text: str, bcp_options: list[BCPOption]) -> BCPOption | None:
        if not bcp_options:
            return None
        source_tokens = self._tokens(text)
        best_score = 0
        best_option: BCPOption | None = None
        for option in bcp_options:
            option_text = " ".join(
                clean_text(value)
                for value in [option.department, option.critical_process, option.short_description]
                if value
            )
            option_tokens = self._tokens(option_text)
            overlap = len(source_tokens & option_tokens)
            if option.critical_process and clean_text(option.critical_process).lower() in clean_text(text).lower():
                overlap += 4
            if overlap > best_score:
                best_score = overlap
                best_option = option
        return best_option if best_score > 0 else None

    def _strategy_maturity(self, option: BCPOption | None) -> tuple[str, float, float]:
        if not option:
            return "Weak", 1.0, 40
        strategies = [
            option.strategy_workplace,
            option.strategy_information_technology,
            option.strategy_people,
            option.strategy_third_party_supplier,
        ]
        present = sum(1 for item in strategies if item and item.strip())
        combined = " ".join(item or "" for item in strategies)
        if present >= 4 and self._has_strong_control_markers(combined):
            return "Strong", 0.6, 92
        if present >= 2:
            return "Partial", 0.8, 72
        return "Weak", 1.0, 40

    def _process_control_maturity(self, process, option: BCPOption | None) -> tuple[str, float, float]:
        strategy_label, strategy_factor, strategy_score = self._strategy_maturity(option)
        documented_fields = sum(
            1
            for value in [process.target_rto_hours, process.owner_role]
            if value not in (None, "")
        )
        if strategy_label == "Strong":
            return strategy_label, strategy_factor, strategy_score
        if strategy_label == "Partial" or documented_fields >= 2:
            return "Partial", 0.8, 72
        return "Weak", 1.0, 40

    def _control_status(self, maturity_label: str) -> str:
        if maturity_label == "Strong":
            return "Yes"
        if maturity_label == "Partial":
            return "Partial"
        return "To-Be-Defined"

    def _text_control_maturity(self, text: str | None) -> tuple[str, float, float]:
        value = clean_text(text).lower()
        if not value or value in {"none", "n/a", "na", "no"}:
            return "Weak", 1.0, 35
        if self._has_strong_control_markers(value):
            return "Strong", 0.6, 90
        return "Partial", 0.8, 70

    def _has_strong_control_markers(self, text: str) -> bool:
        value = text.lower()
        markers = [
            "backup",
            "alternate",
            "secondary",
            "cross-train",
            "remote",
            "vendor",
            "daily",
            "document",
            "restore",
            "redund",
            "spare",
            "fallback",
            "sla",
            "snapshot",
            "sync",
            "manual",
            "loaner",
        ]
        return any(marker in value for marker in markers)

    def _process_underwriter_insight(self, process_score: ProcessScoringResult, process) -> str:
        rto = hours_label(process.target_rto_hours if process else None)
        owner = process.owner_role if process and process.owner_role else "To-Be-Defined"
        matched = process_score.matched_excel_process or "To-Be-Defined"
        return (
            f"Carrier interpretation: {process_score.process} is material because the Essentials JSON lists impact {process_score.impact_score}, "
            f"RTO {rto}, owner {owner}, and {process_score.control_maturity.lower()} recovery-control maturity. "
            f"Gaps / To-Be-Defined: Excel recovery-strategy match is {matched}; attach procedure, test, and owner approval evidence where not supplied. "
            "Grounding: ISO 22301 business impact analysis and risk assessment; DRI PP2-PP4 for risk assessment, BIA, and continuity strategies."
        )

    def _strategy_component_score(self, text: str | None) -> float:
        return self._text_control_maturity(text)[2]

    def _strategy_component_score_from_options(self, bcp_options: list[BCPOption]) -> float:
        values = [self._strategy_maturity(option)[2] for option in bcp_options]
        return self._average(values, default=65)

    def _supplier_control_score(self, essentials: EssentialsData) -> float:
        if not essentials.suppliers:
            return 45
        values = [self._text_control_maturity(supplier.backup_supplier)[2] for supplier in essentials.suppliers]
        return self._average(values, default=45)

    def _equipment_control_score(self, essentials: EssentialsData) -> float:
        if not essentials.equipment:
            return 45
        values = [self._text_control_maturity(item.redundancy)[2] for item in essentials.equipment]
        return self._average(values, default=45)

    def _team_control_score(self, essentials: EssentialsData) -> float:
        if not essentials.team_members:
            return 40
        ratio = sum(1 for member in essentials.team_members if member.alternate_name) / len(essentials.team_members)
        return clamp(45 + (ratio * 55))

    def _application_control_score(self, essentials: EssentialsData) -> float:
        if not essentials.applications:
            return 40
        values = []
        for app in essentials.applications:
            completeness = 0
            if app.backup:
                completeness += 40
            if app.target_rto_hours is not None:
                completeness += 25
            if app.target_rpo_hours is not None:
                completeness += 25
            if app.dependencies:
                completeness += 10
            values.append(completeness)
        return self._average(values, default=40)

    def _pillar_gaps(self, pillar: str, essentials: EssentialsData, bcp_options: list[BCPOption]) -> list[str]:
        gaps: list[str] = []
        if pillar == "Business":
            if not essentials.critical_processes:
                gaps.append("Critical process evidence is missing.")
            if any(process.target_rto_hours is None for process in essentials.critical_processes):
                gaps.append("One or more critical process RTOs are To-Be-Defined.")
            if any(not supplier.backup_supplier for supplier in essentials.suppliers):
                gaps.append("Supplier backup evidence is incomplete.")
        if pillar == "Facility":
            if not essentials.equipment:
                gaps.append("Critical equipment and facility dependency evidence is missing.")
            if any(not item.redundancy for item in essentials.equipment):
                gaps.append("Facility/equipment redundancy evidence is incomplete.")
            if bcp_options and not any(option.strategy_workplace for option in bcp_options):
                gaps.append("Workplace recovery strategy evidence is missing from the Excel options.")
        if pillar == "Employee":
            if not essentials.team_members:
                gaps.append("Key contact and incident role evidence is missing.")
            if any(not member.alternate_name for member in essentials.team_members):
                gaps.append("Incident role alternate coverage is incomplete.")
            gaps.append("Awareness, training, and exercise/testing evidence is To-Be-Defined unless supplied.")
        if pillar == "Cyber":
            if not essentials.applications:
                gaps.append("Critical application/data evidence is missing.")
            if any(not app.backup for app in essentials.applications):
                gaps.append("Application backup evidence is incomplete.")
            if any(app.target_rto_hours is None or app.target_rpo_hours is None for app in essentials.applications):
                gaps.append("Application RTO/RPO evidence is incomplete.")
        return list(dict.fromkeys(gaps))

    def _pillar_drivers(self, pillar: str) -> list[str]:
        return {
            "Business": ["critical process RTOs", "supplier alternatives", "Excel recovery strategies"],
            "Facility": ["critical equipment redundancy", "workplace recovery strategies", "restoration dependencies"],
            "Employee": ["incident roles", "alternate coverage", "training and exercise evidence"],
            "Cyber": ["application RTO/RPO", "backup methods", "technology recovery strategies"],
        }[pillar]

    def _why_carrier_cares(self, pillar: str) -> str:
        return {
            "Business": "Carriers evaluate whether revenue-generating operations can continue or recover before a small interruption becomes a larger loss.",
            "Facility": "Property and business interruption severity depend on facility dependencies, utility exposure, and equipment restoration time.",
            "Employee": "Clear roles, alternates, and communications reduce decision delay, safety uncertainty, and operational drift during a disruption.",
            "Cyber": "Backup quality, RTO/RPO targets, and restore readiness influence cyber outage duration and downstream business interruption.",
        }.get(pillar, "Carrier confidence improves when evidence reduces uncertainty about likelihood, severity, and recovery discipline.")

    def _evidence_generated(self, pillar: str, essentials: EssentialsData) -> str:
        return {
            "Business": f"{len(essentials.critical_processes)} critical processes and {len(essentials.suppliers)} supplier dependencies summarized.",
            "Facility": f"{len(essentials.equipment)} equipment/facility dependencies summarized.",
            "Employee": f"{len(essentials.team_members)} key contacts and incident roles summarized.",
            "Cyber": f"{len(essentials.applications)} critical applications/data records summarized.",
        }[pillar]

    def _next_action(self, pillar: str) -> str:
        return {
            "Business": "Attach process-level recovery procedures, manual workarounds, supplier alternatives, and owner approvals.",
            "Facility": "Validate alternate workplace, utility dependencies, equipment redundancy, and vendor restoration commitments.",
            "Employee": "Confirm alternates, crisis decision rights, notification procedures, training records, and tabletop exercise evidence.",
            "Cyber": "Document backup frequency, restore testing, MFA/access dependencies, and RTO/RPO alignment for critical applications.",
        }[pillar]

    def _gap_next_action(self, gap: str, pillar: str | None) -> str:
        if "financial" in gap.lower() or "revenue" in gap.lower():
            return "Add revenue, margin, extra expense, and restoration-cost assumptions for loss-size analysis."
        if "exercise" in gap.lower() or "training" in gap.lower():
            return "Run a tabletop or restore test and attach after-action notes with corrective action owners."
        if pillar in PILLARS:
            return self._next_action(pillar)
        return "Add the missing evidence to the client folder and regenerate the evidence package."

    def _gap_pillar(self, gap: str) -> str | None:
        value = gap.lower()
        if any(word in value for word in ["supplier", "process", "financial", "revenue"]):
            return "Business"
        if any(word in value for word in ["equipment", "facility", "workplace"]):
            return "Facility"
        if any(word in value for word in ["contact", "role", "alternate", "training", "exercise", "attestation"]):
            return "Employee"
        if any(word in value for word in ["application", "backup", "rto/rpo", "rpo"]):
            return "Cyber"
        return None

    def _criticality_impact(self, value: str | None) -> int:
        text = clean_text(value).lower()
        if any(word in text for word in ["critical", "high", "severe"]):
            return 5
        if any(word in text for word in ["medium", "moderate"]):
            return 3
        if any(word in text for word in ["low", "minor"]):
            return 2
        return 3

    def _impact_score(self, value) -> int:
        if value is None or value == "":
            return 2
        if isinstance(value, (int, float)):
            numeric = float(value)
            if numeric <= 1:
                return 2
            if numeric <= 2:
                return 3
            if numeric <= 3:
                return 5
            return int(clamp(numeric, 1, 5))
        text = clean_text(value).lower()
        if any(word in text for word in ["critical", "severe", "high"]):
            return 5
        if any(word in text for word in ["medium", "moderate"]):
            return 3
        if any(word in text for word in ["low", "minor"]):
            return 2
        return 3

    def _infer_pillar(self, text: str) -> str:
        value = clean_text(text).lower()
        normalized = value.replace("wi-fi", "wifi").replace("e-prescribing", "eprescribing")
        tokens = set(re.findall(r"[a-z0-9]+", normalized))
        if tokens & {"ehr", "eprescribing", "hipaa", "privacy", "portal", "network", "wifi"}:
            return "Cyber"
        keywords = {
            "Cyber": ["ehr", "application", "data", "system", "internet", "network", "it", "cyber", "backup", "cloud", "portal", "wifi", "digital", "eprescribing", "documentation"],
            "Facility": ["facility", "equipment", "site", "workplace", "power", "utility", "hvac", "building"],
            "Employee": ["employee", "staff", "safety", "hr", "people", "incident", "communications", "team"],
            "Business": ["billing", "finance", "sales", "operations", "customer", "claims", "shipping", "procurement", "service", "clinical", "care", "patient", "appointment", "payment"],
        }
        scores = {pillar: sum(1 for word in words if word in tokens) for pillar, words in keywords.items()}
        best = max(scores, key=scores.get)
        return best if scores[best] > 0 else "Business"

    def _tokens(self, text: str) -> set[str]:
        stop = {"and", "the", "for", "with", "from", "critical", "process", "operations", "service"}
        return {token for token in re.findall(r"[a-z0-9]+", clean_text(text).lower()) if len(token) > 2 and token not in stop}

    def _average(self, values: Iterable[float], default: float) -> float:
        values = [float(value) for value in values if value is not None]
        return round(mean(values), 2) if values else default

    def _control_bonus(self, label: str) -> int:
        return {"Strong": 8, "Partial": 3, "Weak": 0}.get(label, 0)


def clamp(value: float, low: float = 0, high: float = 100) -> float:
    return round(max(low, min(high, value)), 2)


def rto_urgency(hours: float | None) -> int:
    if hours is None:
        return 3
    if hours <= 4:
        return 5
    if hours <= 24:
        return 4
    if hours <= 72:
        return 3
    if hours <= 168:
        return 2
    return 1


def threat_risk_score(likelihood: int, impact: int, control_factor: float) -> float:
    score = likelihood * impact * control_factor * 4
    if control_factor >= 1.0:
        score = min(score, 95)
    return round(score, 2)


def band_for_score(score: float) -> str:
    if score >= 90:
        return "Strong / carrier-ready"
    if score >= 75:
        return "Good / discount-supporting with minor gaps"
    if score >= 60:
        return "Moderate / improvement required"
    if score >= 40:
        return "Weak / material gaps"
    return "High risk / not carrier-ready"
