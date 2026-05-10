from pydantic import BaseModel, Field


class ScoreBand(BaseModel):
    label: str
    explanation: str


class PillarScore(BaseModel):
    pillar: str
    score: float
    band: str
    explanation: str
    drivers: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)


class ProcessScore(BaseModel):
    process: str
    pillar: str
    readiness_score: float
    residual_risk: float
    rto_urgency: float
    control_maturity: float
    explanation: str


class RiskRegistryItem(BaseModel):
    risk: str
    pillar: str
    likelihood: int
    impact: int
    existing_control: bool
    residual_risk_score: float
    potential_loss_drivers: list[str]
    recommended_mitigation: str
    insurance_relevance: str


class AssessmentResult(BaseModel):
    assessment_id: str
    company_id: str
    company_name: str
    overall_readiness_score: float
    risk_level_label: str
    pillar_scores: list[PillarScore]
    process_scores: list[ProcessScore]
    risk_registry: list[RiskRegistryItem]
    top_gaps: list[str]
    recommendations: list[str]
    standards_alignment: list[dict[str, str]]
    underwriting_summary: str
