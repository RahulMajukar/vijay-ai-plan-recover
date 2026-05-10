from __future__ import annotations

from datetime import date

from backend.schemas.report_model import (
    EssentialsData,
    EvidencePackageReportModel,
    ReportSection,
    ScoringSummary,
    StandardsContext,
    YellowHighlightInventory,
)
from backend.services.input_parser import hours_label
from backend.services.llm_service import LLMService


class InsuraCastReportAgent:
    name = "insuracast_report_agent"

    def __init__(self, llm_service: LLMService | None = None):
        self.llm_service = llm_service or LLMService.from_env()

    def generate(
        self,
        essentials: EssentialsData,
        scoring: ScoringSummary,
        standards_context: StandardsContext,
        yellow_highlight_inventory: YellowHighlightInventory,
    ) -> EvidencePackageReportModel:
        company = essentials.profile.company_name
        generated_date = date.today().isoformat()
        top_strengths = self._top_strengths(scoring)
        residual_exposures = self._residual_exposures(scoring)
        business_profile = self._business_profile(essentials)
        program_overview = self._program_overview(scoring, standards_context)
        disruption_likelihood = self._disruption_likelihood(scoring)
        loss_size_duration = self._loss_size_duration(essentials, scoring)
        operational_discipline = self._operational_discipline(essentials)
        premium_narrative = self._premium_discount_support_narrative(company, scoring, residual_exposures)

        return EvidencePackageReportModel(
            company_name=company,
            generated_date=generated_date,
            request_note=(
                f"This InsuraCast evidence package for {company} supports underwriting discussions by summarizing "
                "business continuity readiness, risk posture, disruption likelihood, expected loss size and duration, "
                "operational discipline, standards alignment, gaps, and recommended next actions. The premium discount "
                "support narrative is evidence-based and does not promise any premium outcome."
            ),
            executive_summary=ReportSection(
                title="Executive Summary",
                body=(
                    f"{company} has an overall readiness score of {scoring.overall_readiness_score} "
                    f"({scoring.overall_band}). The score is deterministic and based on the selected Essentials JSON "
                    "and Excel recovery-option evidence. The carrier-facing conclusion is limited to documented risk "
                    "posture, residual exposures, and To-Be-Defined gaps; it does not claim a formal assurance result or promise "
                    "a premium outcome."
                ),
                bullets=[
                    f"Key strengths: {', '.join(top_strengths) if top_strengths else 'To-Be-Defined'}",
                    f"Residual exposures: {', '.join(residual_exposures) if residual_exposures else 'To-Be-Defined'}",
                    "Carrier-facing summary: evidence is organized to support underwriting discussions and premium discount support narrative review.",
                ],
            ),
            business_profile=business_profile,
            program_overview=program_overview,
            four_pillar_summary=scoring.pillar_scores,
            overall_readiness_score=scoring.overall_readiness_score,
            disruption_likelihood_summary=disruption_likelihood,
            loss_size_duration_summary=loss_size_duration,
            operational_discipline_summary=operational_discipline,
            standards_alignment=standards_context.mappings,
            risk_registry=scoring.risk_registry or scoring.top_risks,
            gaps_and_recommendations=scoring.top_gaps,
            insurance_relevance=scoring.insurance_relevance,
            premium_discount_support_narrative=premium_narrative,
            underwriter_insights={
                "Executive Summary": [
                    "The report frames continuity evidence as underwriting support rather than a promised premium result.",
                    "The risk posture is strongest where client-supplied evidence is complete and recovery controls are documented.",
                ],
                "Disruption Likelihood": self._disruption_underwriter_insights(scoring),
                "Loss Size and Duration": [
                    loss_size_duration,
                    "Quantified loss estimates should be updated when revenue, margin, extra expense, and restoration-cost assumptions are supplied.",
                ],
                "Operational Discipline": [
                    operational_discipline,
                    "Exercise/testing evidence, executive attestation, and corrective-action closure should be attached when available.",
                ],
            },
            critical_process_lines=self._critical_process_lines(essentials),
            application_lines=self._application_lines(essentials),
            downtime_curve_lines=self._downtime_curve_lines(essentials),
            restoration_driver_lines=self._restoration_driver_lines(essentials),
            operational_discipline_evidence=self._operational_discipline_evidence(essentials),
        )

    def _business_profile(self, essentials: EssentialsData) -> ReportSection:
        profile = essentials.profile
        location = ", ".join(part for part in [profile.city, profile.state] if part) or "Location To-Be-Defined"
        services = ", ".join(profile.services) if profile.services else "Services To-Be-Defined"
        notes = "; ".join(profile.continuity_notes) if profile.continuity_notes else "Continuity notes To-Be-Defined"
        missing = self._profile_gap_summary(essentials.source_gaps)
        return ReportSection(
            title="Business Profile",
            body=(
                f"{profile.industry or 'Industry To-Be-Defined'} operation in {location}; employee count "
                f"{profile.employees_total if profile.employees_total is not None else 'To-Be-Defined'}; operating hours "
                f"{profile.operating_hours or 'To-Be-Defined'}. Services documented in the Essentials JSON: {services}. "
                f"Continuity notes supplied by the client: {notes}. Carrier relevance: this profile establishes the exposure context "
                "for business interruption, cyber outage, property/facility dependency, and employee response review. "
                f"Gaps / To-Be-Defined: {missing}"
            ),
        )

    def _program_overview(self, scoring: ScoringSummary, standards_context: StandardsContext) -> ReportSection:
        score_text = "; ".join(f"{item.pillar} {item.score}" for item in scoring.pillar_scores)
        strengths = ", ".join(self._top_strengths(scoring)) or "To-Be-Defined"
        exposures = ", ".join(self._residual_exposures(scoring)[:2]) or "To-Be-Defined"
        gaps = self._gap_summary(scoring)
        standards = self._standards_summary(standards_context)
        return ReportSection(
            title="Program Overview",
            body=(
                f"Overall, the program evidence supports a {scoring.overall_band.lower()} view of risk posture for underwriting review, "
                f"with an overall readiness score of {scoring.overall_readiness_score}. Pillar scores: {score_text}. "
                f"Documented strengths include {strengths}. Principal residual exposures include {exposures}. "
                f"The evidence package supports underwriting discussions and a premium discount support narrative by separating documented facts "
                f"from Gaps / To-Be-Defined items. Standards grounding: {standards}. Priority next actions: {gaps} "
                "No premium outcome or formal assurance result is asserted."
            ),
        )

    def _disruption_likelihood(self, scoring: ScoringSummary) -> str:
        if not scoring.top_risks:
            return "Disruption likelihood is To-Be-Defined because the risk registry has no rows."
        leading = scoring.top_risks[0]
        return (
            f"The leading residual risk is {leading.threat}, with likelihood {leading.likelihood}, impact {leading.impact}, "
            f"control status {leading.controls}, and residual risk score {leading.residual_risk_score}. "
            "The risk score is a deterministic residual exposure indicator, not a readiness score. "
            "The table supports underwriting discussions by showing why each scenario matters to loss likelihood, loss severity, "
            "period of restoration, and recommended mitigation."
        )

    def _loss_size_duration(self, essentials: EssentialsData, scoring: ScoringSummary) -> str:
        shortest = min(
            essentials.critical_processes,
            key=lambda item: item.target_rto_hours if item.target_rto_hours is not None else 999999,
            default=None,
        )
        if not shortest:
            return "Loss size and duration are To-Be-Defined because no critical processes were supplied."
        app_count = len(essentials.applications)
        return (
            f"The shortest supplied process RTO is {hours_label(shortest.target_rto_hours)} for {shortest.process}. "
            f"The package also summarizes {app_count} application/data RTO/RPO records. Expected loss size remains "
            "To-Be-Defined until revenue, margin, extra expense, and restoration-cost assumptions are supplied; duration "
            "is grounded in process RTOs, application RTO/RPO, equipment dependencies, and supplier dependencies."
        )

    def _operational_discipline(self, essentials: EssentialsData) -> str:
        alternate_count = sum(1 for member in essentials.team_members if member.alternate_name)
        return (
            f"Operational discipline evidence includes {len(essentials.team_members)} key contacts, {alternate_count} documented alternates, "
            f"{len(essentials.critical_processes)} critical processes, {len(essentials.applications)} application/data records, "
            f"{len(essentials.equipment)} equipment records, and {len(essentials.suppliers)} supplier dependencies. "
            "Governance, exercise/testing, maintenance, and crisis decision-rights evidence should be attached when available; otherwise they remain To-Be-Defined."
        )

    def _premium_discount_support_narrative(self, company: str, scoring: ScoringSummary, exposures: list[str]) -> str:
        exposure_text = ", ".join(exposures[:3]) if exposures else "To-Be-Defined exposures"
        narrative = (
            f"{company} is presenting this evidence package to support underwriting discussions and a premium discount support narrative. "
            f"The overall readiness score is {scoring.overall_readiness_score} ({scoring.overall_band}), with residual exposures including {exposure_text}. "
            "The package does not promise a premium outcome; it gives the carrier structured evidence of risk posture, recovery targets, controls, gaps, and next actions."
        )
        if self.llm_service.use_mock:
            return narrative
        return narrative

    def _disruption_underwriter_insights(self, scoring: ScoringSummary) -> list[str]:
        insights = []
        for risk in scoring.top_risks[:2]:
            drivers = "; ".join(risk.potential_loss_drivers[:2]) or "To-Be-Defined"
            insights.append(
                f"{risk.underwriter_insight} Potential loss drivers: {drivers}. Insurance relevance: {risk.insurance_relevance}"
            )
        return insights or ["Disruption likelihood is To-Be-Defined until risk rows are generated from client evidence."]

    def _profile_gap_summary(self, source_gaps: list[str]) -> str:
        profile_terms = ["industry", "employee", "operating hours", "company name"]
        gaps = [gap for gap in source_gaps if any(term in gap.lower() for term in profile_terms)]
        return "; ".join(gaps) if gaps else "No missing company profile fields were detected in the selected Essentials JSON."

    def _gap_summary(self, scoring: ScoringSummary) -> str:
        if not scoring.top_gaps:
            return "No priority gaps were generated."
        parts = []
        seen_actions = set()
        for gap in scoring.top_gaps:
            if gap.recommended_next_action in seen_actions:
                continue
            missing = gap.missing_evidence.rstrip(".")
            action = gap.recommended_next_action.rstrip(".")
            parts.append(f"{missing}. Next action: {action}.")
            seen_actions.add(gap.recommended_next_action)
            if len(parts) == 2:
                break
        return " ".join(parts)

    def _standards_summary(self, standards_context: StandardsContext) -> str:
        iso_topics = ", ".join(standards_context.iso_topics_found[:3]) or "ISO 22301 BIA/risk assessment topics"
        dri_topics = ", ".join(standards_context.dri_topics_found[:3]) or "DRI Professional Practices PP1-PP4"
        return f"ISO 22301 topics used: {iso_topics}; DRI topics used: {dri_topics}"

    def _critical_process_lines(self, essentials: EssentialsData) -> list[str]:
        lines = [
            f"{item.process}: RTO {hours_label(item.target_rto_hours)}; criticality {item.criticality or 'To-Be-Defined'}; owner {item.owner_role or 'To-Be-Defined'}"
            for item in essentials.critical_processes
        ]
        return lines or ["Critical processes: To-Be-Defined."]

    def _application_lines(self, essentials: EssentialsData) -> list[str]:
        lines = [
            f"{item.application}: RTO {hours_label(item.target_rto_hours)}, RPO {hours_label(item.target_rpo_hours)}; backup {item.backup or 'To-Be-Defined'}"
            for item in essentials.applications
        ]
        return lines or ["Critical applications/data: To-Be-Defined."]

    def _downtime_curve_lines(self, essentials: EssentialsData) -> list[str]:
        process = min(
            essentials.critical_processes,
            key=lambda item: item.target_rto_hours if item.target_rto_hours is not None else 999999,
            default=None,
        )
        name = process.process if process else "critical operations"
        rto = hours_label(process.target_rto_hours if process else None)
        return [
            f"0-4 hours: triage safety, communications, and manual workaround options for {name}.",
            f"Target RTO: {name} should be restored within {rto} if supplied controls operate as expected.",
            "1-3 days: backlog, service commitments, supplier escalation, and customer communications become loss drivers.",
            "5+ days: quantify business income, extra expense, contractual, compliance, and reputation impacts; financial assumptions are To-Be-Defined unless supplied.",
        ]

    def _restoration_driver_lines(self, essentials: EssentialsData) -> list[str]:
        apps = ", ".join(item.application for item in essentials.applications[:3]) or "critical applications To-Be-Defined"
        equipment = ", ".join(item.equipment for item in essentials.equipment[:3]) or "critical equipment To-Be-Defined"
        suppliers = ", ".join(item.supplier for item in essentials.suppliers[:3]) or "supplier dependencies To-Be-Defined"
        return [
            f"Technology and data restoration dependencies: {apps}.",
            f"Facility and equipment restoration dependencies: {equipment}.",
            f"Supplier restoration dependencies: {suppliers}.",
            "Crisis authority, communications cadence, exercise evidence, and restore-test evidence should be confirmed before carrier submission.",
        ]

    def _operational_discipline_evidence(self, essentials: EssentialsData) -> list[str]:
        return [
            f"Governance evidence: {len(essentials.team_members)} response contacts supplied; executive attestation To-Be-Defined unless attached.",
            f"Plan evidence: {len(essentials.critical_processes)} critical processes and {len(essentials.applications)} application/data records supplied.",
            "Exercise/maintenance evidence: To-Be-Defined unless tabletop, restore-test, or maintenance records are supplied.",
            "Crisis decision-rights evidence: To-Be-Defined unless authority and escalation records are supplied.",
        ]

    def _top_strengths(self, scoring: ScoringSummary) -> list[str]:
        return [
            f"{score.pillar} score {score.score}"
            for score in sorted(scoring.pillar_scores, key=lambda item: item.score, reverse=True)[:2]
        ]

    def _residual_exposures(self, scoring: ScoringSummary) -> list[str]:
        return [risk.threat for risk in scoring.top_risks[:3]]
