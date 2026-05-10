from typing import Any

from pydantic import BaseModel, Field


class CompanyProfile(BaseModel):
    company_name: str = "Unknown Company"
    industry: str | None = None
    employees_total: int | None = None
    operating_hours: str | None = None
    city: str | None = None
    state: str | None = None
    services: list[str] = Field(default_factory=list)
    continuity_notes: list[str] = Field(default_factory=list)


class TeamMember(BaseModel):
    name: str
    role: str
    email: str | None = None
    mobile: str | None = None
    alternate_name: str | None = None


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


class KeySupplier(BaseModel):
    supplier: str
    service_or_product: str | None = None
    disruption_impact: str | None = None
    backup_supplier: str | None = None
    criticality: str | None = None


class IntakeData(BaseModel):
    company_id: str
    assessment_id: str
    profile: CompanyProfile
    team_members: list[TeamMember] = Field(default_factory=list)
    critical_processes: list[CriticalProcess] = Field(default_factory=list)
    applications: list[CriticalApplication] = Field(default_factory=list)
    equipment: list[CriticalEquipment] = Field(default_factory=list)
    suppliers: list[KeySupplier] = Field(default_factory=list)
    source_gaps: list[str] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)
