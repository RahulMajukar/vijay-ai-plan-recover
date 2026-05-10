from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from backend.app.schemas.intake import (
    CompanyProfile,
    CriticalApplication,
    CriticalEquipment,
    CriticalProcess,
    IntakeData,
    KeySupplier,
    TeamMember,
)
from backend.app.scoring.score_model import parse_hours


class IntakeAgent:
    name = "intake_agent"

    def parse(self, path: Path, company_id: str, assessment_id: str) -> IntakeData:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        profile_raw = raw.get("step1_company", raw.get("company", {}))
        profile = CompanyProfile(**{k: v for k, v in profile_raw.items() if k in CompanyProfile.model_fields})

        team = []
        for item in raw.get("step2_team_members", raw.get("team_members", [])):
            alternate = item.get("alternate") or {}
            team.append(
                TeamMember(
                    name=item.get("name", "Unnamed"),
                    role=item.get("role", "Unspecified role"),
                    email=item.get("email"),
                    mobile=item.get("mobile"),
                    alternate_name=alternate.get("name") if isinstance(alternate, dict) else str(alternate),
                )
            )

        processes = [
            CriticalProcess(
                category=item.get("category"),
                process=item.get("process", item.get("name", "Unnamed process")),
                criticality=item.get("criticality"),
                owner_role=item.get("owner_role"),
                target_rto_hours=parse_hours(item.get("target_rto_hours") or item.get("rto") or item.get("Recovery Time Objective")),
                target_rpo_hours=parse_hours(item.get("target_rpo_hours") or item.get("rpo")),
            )
            for item in raw.get("step3_critical_processes", raw.get("critical_processes", []))
        ]

        applications = []
        for item in raw.get("step4_critical_applications_data", raw.get("applications", [])):
            targets = item.get("targets") or {}
            applications.append(
                CriticalApplication(
                    application=item.get("application", item.get("name", "Unnamed application")),
                    data_location=item.get("data_location"),
                    backup=self._stringify(item.get("backup")),
                    target_rto_hours=parse_hours(targets.get("rto_hours") if isinstance(targets, dict) else item.get("target_rto_hours")),
                    target_rpo_hours=parse_hours(targets.get("rpo_hours") if isinstance(targets, dict) else item.get("target_rpo_hours")),
                    dependencies=item.get("dependencies") or [],
                )
            )

        equipment = []
        for item in raw.get("step5_critical_equipment", raw.get("equipment", [])):
            targets = item.get("targets") or {}
            equipment.append(
                CriticalEquipment(
                    equipment=item.get("equipment", item.get("name", "Unnamed equipment")),
                    location=item.get("location"),
                    redundancy=item.get("redundancy"),
                    target_rto_hours=parse_hours(targets.get("rto_hours") if isinstance(targets, dict) else item.get("target_rto_hours")),
                )
            )

        suppliers = [
            KeySupplier(
                supplier=item.get("supplier", item.get("name", "Unnamed supplier")),
                service_or_product=item.get("service_or_product"),
                disruption_impact=item.get("disruption_impact"),
                backup_supplier=item.get("backup_supplier"),
                criticality=item.get("criticality"),
            )
            for item in raw.get("step6_key_suppliers", raw.get("suppliers", []))
        ]

        gaps = self._validate(profile, team, processes, applications, equipment, suppliers)
        stable_company = re.sub(r"[^a-zA-Z0-9]+", "-", profile.company_name.lower()).strip("-") or company_id
        return IntakeData(
            company_id=stable_company,
            assessment_id=assessment_id,
            profile=profile,
            team_members=team,
            critical_processes=processes,
            applications=applications,
            equipment=equipment,
            suppliers=suppliers,
            source_gaps=gaps,
            raw=raw,
        )

    def _validate(self, profile, team, processes, applications, equipment, suppliers) -> list[str]:
        gaps: list[str] = []
        if profile.company_name == "Unknown Company":
            gaps.append("Company name is missing.")
        if not team:
            gaps.append("Incident response contacts are missing.")
        if any(not member.alternate_name for member in team):
            gaps.append("Some response team members do not have alternates.")
        if any(process.target_rto_hours is None for process in processes):
            gaps.append("Some critical processes do not have a target RTO.")
        if any(app.target_rpo_hours is None for app in applications):
            gaps.append("Some critical applications/data do not have a target RPO.")
        if not equipment:
            gaps.append("Critical equipment inventory is missing.")
        if any(not supplier.backup_supplier for supplier in suppliers):
            gaps.append("Some key suppliers do not have backup supplier evidence.")
        return gaps

    def _stringify(self, value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, dict):
            return "; ".join(f"{key}: {val}" for key, val in value.items() if val is not None)
        if isinstance(value, list):
            return "; ".join(str(item) for item in value)
        return str(value)
