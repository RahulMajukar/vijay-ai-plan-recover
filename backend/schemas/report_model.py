from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


PILLARS = ["Business", "Facility", "Employee", "Cyber"]


class CompanyProfile(BaseModel):
    company_name: str = "Unknown Company"
    street_address: str | None = None
    city: str | None = None
    state: str | None = None
    zip_code: str | None = None
    industry: str | None = None
    employees_total: int | None = None
    operating_hours: str | None = None
    services: list[str] = Field(default_factory=list)
    continuity_notes: list[str] = Field(default_factory=list)


class TeamMember(BaseModel):
    name: str
    role: str
    email: str | None = None
    mobile: str | None = None
    alternate_name: str | None = None
    alternate_mobile: str | None = None


class CriticalProcess(BaseModel):
    category: str | None = None
    process: str
    criticality: str | None = None
    owner_role: str | None = None
    target_rto_hours: float | None = None
    target_rpo_hours: float | None = None


class CriticalApplication(BaseModel):
    application: str
    data_location: str | None = None
    backup: str | None = None
    target_rto_hours: float | None = None
    target_rpo_hours: float | None = None
    dependencies: list[str] = Field(default_factory=list)


class CriticalEquipment(BaseModel):
    equipment: str
    location: str | None = None
    redundancy: str | None = None
    target_rto_hours: float | None = None
    target_rpo_hours: float | None = None


class SupplierDependency(BaseModel):
    supplier: str
    contact_name: str | None = None
    email: str | None = None
    mobile: str | None = None
    service_or_product: str | None = None
    disruption_impact: str | None = None
    backup_supplier: str | None = None
    criticality: str | None = None


class EssentialsData(BaseModel):
    client_id: str
    profile: CompanyProfile
    team_members: list[TeamMember] = Field(default_factory=list)
    critical_processes: list[CriticalProcess] = Field(default_factory=list)
    applications: list[CriticalApplication] = Field(default_factory=list)
    equipment: list[CriticalEquipment] = Field(default_factory=list)
    suppliers: list[SupplierDependency] = Field(default_factory=list)
    source_gaps: list[str] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)


class BCPOption(BaseModel):
    department: str | None = None
    critical_process: str | None = None
    short_description: str | None = None
    financial_impact: Any = None
    compliance_regulatory_impact: Any = None
    employee_health_safety_impact: Any = None
    operational_impact: Any = None
    reputation_impact: Any = None
    recovery_time_objective: Any = None
    strategy_workplace: str | None = None
    strategy_information_technology: str | None = None
    strategy_people: str | None = None
    strategy_third_party_supplier: str | None = None
    sheet: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class YellowHighlightItem(BaseModel):
    section_name: str
    location_type: str
    location: str
    paragraph_index: int | None = None
    table_index: int | None = None
    row_index: int | None = None
    column_index: int | None = None
    run_indices: list[int] = Field(default_factory=list)
    existing_highlighted_text: str
    replacement_type: str
    source_data_needed: list[str]
    generation_method: str


class YellowHighlightInventory(BaseModel):
    template_path: str
    item_count: int
    items: list[YellowHighlightItem] = Field(default_factory=list)


class PillarScore(BaseModel):
    pillar: str
    score: float
    band: str
    explanation: str
    drivers: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    insurance_line: str
    why_carrier_cares: str
    evidence_generated: str
    next_action: str


class ProcessScoringResult(BaseModel):
    process: str
    pillar: str
    impact_score: int
    rto_urgency: int
    control_maturity: str
    control_factor: float
    residual_risk_score: float
    readiness_score: float
    matched_excel_process: str | None = None
    explanation: str


class RiskRegistryItem(BaseModel):
    risk: str
    threat: str
    pillar: str
    likelihood: int
    impact: int
    controls: str
    control_exists: bool
    control_factor: float
    residual_risk_score: float
    potential_loss_drivers: list[str] = Field(default_factory=list)
    underwriter_insight: str
    insurance_relevance: str
    recommended_mitigation: str


class GapRecommendation(BaseModel):
    missing_evidence: str
    why_carrier_cares: str
    recommended_next_action: str
    priority: str
    pillar: str | None = None


class InsuranceRelevanceItem(BaseModel):
    pillar: str
    score: float
    insurance_line: str
    why_carrier_cares: str
    evidence_generated: str
    gap_next_action: str


class StandardsAlignmentItem(BaseModel):
    standard: str
    clause_or_practice: str
    topic: str
    evidence_components: str
    alignment_summary: str
    gap_or_to_be_defined: str


class StandardsContext(BaseModel):
    iso_source_path: str
    dri_source_path: str
    iso_topics_found: list[str] = Field(default_factory=list)
    dri_topics_found: list[str] = Field(default_factory=list)
    mappings: list[StandardsAlignmentItem] = Field(default_factory=list)


class ScoringSummary(BaseModel):
    company_name: str
    overall_readiness_score: float
    overall_band: str
    scores: dict[str, float]
    pillar_scores: list[PillarScore]
    process_scores: list[ProcessScoringResult]
    risk_registry: list[RiskRegistryItem] = Field(default_factory=list)
    top_risks: list[RiskRegistryItem]
    top_gaps: list[GapRecommendation]
    insurance_relevance: list[InsuranceRelevanceItem]


class ReportSection(BaseModel):
    title: str
    body: str = ""
    bullets: list[str] = Field(default_factory=list)


class EvidencePackageReportModel(BaseModel):
    company_name: str
    generated_date: str
    request_note: str
    executive_summary: ReportSection
    business_profile: ReportSection
    program_overview: ReportSection
    four_pillar_summary: list[PillarScore]
    overall_readiness_score: float
    disruption_likelihood_summary: str
    loss_size_duration_summary: str
    operational_discipline_summary: str
    standards_alignment: list[StandardsAlignmentItem]
    risk_registry: list[RiskRegistryItem]
    gaps_and_recommendations: list[GapRecommendation]
    insurance_relevance: list[InsuranceRelevanceItem]
    premium_discount_support_narrative: str
    underwriter_insights: dict[str, list[str]] = Field(default_factory=dict)
    critical_process_lines: list[str] = Field(default_factory=list)
    application_lines: list[str] = Field(default_factory=list)
    downtime_curve_lines: list[str] = Field(default_factory=list)
    restoration_driver_lines: list[str] = Field(default_factory=list)
    operational_discipline_evidence: list[str] = Field(default_factory=list)
