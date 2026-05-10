from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from backend.schemas.report_model import (
    BCPOption,
    CompanyProfile,
    CriticalApplication,
    CriticalEquipment,
    CriticalProcess,
    EssentialsData,
    SupplierDependency,
    TeamMember,
)


def parse_hours(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = clean_text(str(value)).strip().lower()
    if text in {"immediate", "now", "zero", "0"}:
        return 0.0
    match = re.search(r"(\d+(?:\.\d+)?)", text)
    if not match:
        return None
    number = float(match.group(1))
    if "month" in text:
        return number * 24 * 30
    if "week" in text:
        return number * 24 * 7
    if "day" in text:
        return number * 24
    if "minute" in text:
        return number / 60
    return number


def hours_label(hours: float | None) -> str:
    if hours is None:
        return "To-Be-Defined"
    if hours == 0:
        return "Immediate"
    if hours < 1:
        return f"{hours * 60:g} minutes"
    if hours < 24:
        return f"{hours:g} hours"
    days = hours / 24
    if days < 7:
        return f"{days:g} days"
    weeks = days / 7
    return f"{weeks:g} weeks"


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    replacements = {
        "â€“": "-",
        "â€”": "-",
        "â€˜": "'",
        "â€™": "'",
        "â€œ": '"',
        "â€�": '"',
        "â€¢": "-",
        "â†’": "->",
        "\u2013": "-",
        "\u2014": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2192": "->",
    }
    for bad, good in replacements.items():
        text = text.replace(bad, good)
    return text.strip()


def stringify(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, dict):
        parts = [f"{clean_text(key)}: {clean_text(val)}" for key, val in value.items() if val not in (None, "")]
        return "; ".join(parts) or None
    if isinstance(value, list):
        parts = [clean_text(item) for item in value if item not in (None, "")]
        return "; ".join(parts) or None
    return clean_text(value)


class InputParser:
    def load_essentials_json(self, path: Path | str) -> EssentialsData:
        json_path = Path(path)
        raw = json.loads(json_path.read_text(encoding="utf-8-sig"))
        client_id = json_path.parent.name or json_path.stem

        profile_raw = self._first_dict(raw, "step1_company", "company_profile", "company", "profile") or raw
        profile = CompanyProfile(
            company_name=clean_text(profile_raw.get("company_name") or profile_raw.get("name") or "Unknown Company"),
            street_address=clean_text(profile_raw.get("street_address") or profile_raw.get("address")) or None,
            city=clean_text(profile_raw.get("city")) or None,
            state=clean_text(profile_raw.get("state")) or None,
            zip_code=clean_text(profile_raw.get("zip_code") or profile_raw.get("zip")) or None,
            industry=clean_text(profile_raw.get("industry")) or None,
            employees_total=self._parse_int(profile_raw.get("employees_total") or profile_raw.get("employee_count")),
            operating_hours=clean_text(profile_raw.get("operating_hours")) or None,
            services=self._string_list(profile_raw.get("services")),
            continuity_notes=self._string_list(profile_raw.get("continuity_notes") or profile_raw.get("notes")),
        )

        team = [self._parse_team_member(item) for item in self._first_list(raw, "step2_team_members", "team_members", "key_contacts", "contacts")]
        processes = [self._parse_process(item) for item in self._first_list(raw, "step3_critical_processes", "critical_processes", "processes")]
        applications = [
            self._parse_application(item)
            for item in self._first_list(
                raw,
                "step4_critical_applications_data",
                "critical_applications_data",
                "critical_applications",
                "applications",
            )
        ]
        equipment = [self._parse_equipment(item) for item in self._first_list(raw, "step5_critical_equipment", "critical_equipment", "equipment")]
        suppliers = [
            self._parse_supplier(item)
            for item in self._first_list(
                raw,
                "step6_key_suppliers",
                "key_suppliers",
                "supplier_dependencies",
                "critical_third_party_suppliers",
                "suppliers",
            )
        ]

        return EssentialsData(
            client_id=client_id,
            profile=profile,
            team_members=team,
            critical_processes=processes,
            applications=applications,
            equipment=equipment,
            suppliers=suppliers,
            source_gaps=self._source_gaps(profile, team, processes, applications, equipment, suppliers),
            raw=raw,
        )

    def load_bcp_options(self, path: Path | str) -> list[BCPOption]:
        workbook_path = Path(path)
        if not workbook_path.exists():
            raise FileNotFoundError(f"BCP scoring workbook not found: {workbook_path}")
        workbook = load_workbook(workbook_path, data_only=True)
        options: list[BCPOption] = []
        for worksheet in workbook.worksheets:
            rows = list(worksheet.iter_rows(values_only=True))
            if not rows:
                continue
            headers = [clean_text(cell) for cell in rows[0]]
            for row in rows[1:]:
                record = {headers[index]: row[index] for index in range(min(len(headers), len(row))) if headers[index]}
                if not any(value not in (None, "") for value in record.values()):
                    continue
                normalized = {self._normalize_key(key): value for key, value in record.items()}
                options.append(
                    BCPOption(
                        department=stringify(normalized.get("department")),
                        critical_process=stringify(normalized.get("criticalprocess")),
                        short_description=stringify(normalized.get("shortdescription")),
                        financial_impact=normalized.get("financialimpact"),
                        compliance_regulatory_impact=normalized.get("complianceregulatoryimpact"),
                        employee_health_safety_impact=normalized.get("employeehealthsafetyimpact"),
                        operational_impact=normalized.get("operationalimpact"),
                        reputation_impact=normalized.get("reputationimpact"),
                        recovery_time_objective=normalized.get("recoverytimeobjective"),
                        strategy_workplace=stringify(normalized.get("recoverystrategyforlossofworkplace")),
                        strategy_information_technology=stringify(normalized.get("recoverystrategyforlossofinformationtechnology")),
                        strategy_people=stringify(normalized.get("recoverystrategyforlossofpeople")),
                        strategy_third_party_supplier=stringify(normalized.get("recoverystrategyforlossofcriticalthirdpartysupplier")),
                        sheet=worksheet.title,
                        raw=record,
                    )
                )
        return options

    def _parse_team_member(self, item: dict[str, Any]) -> TeamMember:
        alternate = item.get("alternate") or {}
        if isinstance(alternate, dict):
            alternate_name = clean_text(alternate.get("name")) or None
            alternate_mobile = clean_text(alternate.get("mobile")) or None
        else:
            alternate_name = clean_text(alternate) or None
            alternate_mobile = None
        return TeamMember(
            name=clean_text(item.get("name") or "Unnamed"),
            role=clean_text(item.get("role") or item.get("title") or "Unspecified role"),
            email=clean_text(item.get("email")) or None,
            mobile=clean_text(item.get("mobile") or item.get("phone")) or None,
            alternate_name=alternate_name,
            alternate_mobile=alternate_mobile,
        )

    def _parse_process(self, item: dict[str, Any]) -> CriticalProcess:
        return CriticalProcess(
            category=clean_text(item.get("category") or item.get("department")) or None,
            process=clean_text(item.get("process") or item.get("name") or item.get("critical_process") or "Unnamed process"),
            criticality=clean_text(item.get("criticality")) or None,
            owner_role=clean_text(item.get("owner_role") or item.get("owner")) or None,
            target_rto_hours=parse_hours(item.get("target_rto_hours") or item.get("rto") or item.get("Recovery Time Objective")),
            target_rpo_hours=parse_hours(item.get("target_rpo_hours") or item.get("rpo")),
        )

    def _parse_application(self, item: dict[str, Any]) -> CriticalApplication:
        targets = item.get("targets") if isinstance(item.get("targets"), dict) else {}
        return CriticalApplication(
            application=clean_text(item.get("application") or item.get("name") or item.get("system") or "Unnamed application"),
            data_location=clean_text(item.get("data_location") or item.get("location")) or None,
            backup=stringify(item.get("backup") or item.get("backup_method")),
            target_rto_hours=parse_hours(targets.get("rto_hours") or item.get("target_rto_hours") or item.get("rto")),
            target_rpo_hours=parse_hours(targets.get("rpo_hours") or item.get("target_rpo_hours") or item.get("rpo")),
            dependencies=self._string_list(item.get("dependencies")),
        )

    def _parse_equipment(self, item: dict[str, Any]) -> CriticalEquipment:
        targets = item.get("targets") if isinstance(item.get("targets"), dict) else {}
        return CriticalEquipment(
            equipment=clean_text(item.get("equipment") or item.get("name") or "Unnamed equipment"),
            location=clean_text(item.get("location")) or None,
            redundancy=clean_text(item.get("redundancy") or item.get("backup")) or None,
            target_rto_hours=parse_hours(targets.get("rto_hours") or item.get("target_rto_hours") or item.get("rto")),
            target_rpo_hours=parse_hours(targets.get("rpo_hours") or item.get("target_rpo_hours") or item.get("rpo")),
        )

    def _parse_supplier(self, item: dict[str, Any]) -> SupplierDependency:
        return SupplierDependency(
            supplier=clean_text(item.get("supplier") or item.get("name") or "Unnamed supplier"),
            contact_name=clean_text(item.get("contact_name")) or None,
            email=clean_text(item.get("email")) or None,
            mobile=clean_text(item.get("mobile") or item.get("phone")) or None,
            service_or_product=clean_text(item.get("service_or_product") or item.get("service")) or None,
            disruption_impact=clean_text(item.get("disruption_impact") or item.get("impact")) or None,
            backup_supplier=clean_text(item.get("backup_supplier") or item.get("alternate_supplier")) or None,
            criticality=clean_text(item.get("criticality")) or None,
        )

    def _source_gaps(
        self,
        profile: CompanyProfile,
        team: list[TeamMember],
        processes: list[CriticalProcess],
        applications: list[CriticalApplication],
        equipment: list[CriticalEquipment],
        suppliers: list[SupplierDependency],
    ) -> list[str]:
        gaps: list[str] = []
        if profile.company_name == "Unknown Company":
            gaps.append("Company name is missing.")
        if not profile.industry:
            gaps.append("Industry is missing.")
        if profile.employees_total is None:
            gaps.append("Employee count is missing.")
        if not profile.operating_hours:
            gaps.append("Operating hours are missing.")
        if not team:
            gaps.append("Key contacts or incident response roles are missing.")
        if any(not member.alternate_name for member in team):
            gaps.append("One or more key contacts does not have an alternate.")
        if not processes:
            gaps.append("Critical processes are missing.")
        if any(process.target_rto_hours is None for process in processes):
            gaps.append("One or more critical processes is missing an RTO.")
        if not applications:
            gaps.append("Critical applications/data are missing.")
        if any(app.target_rto_hours is None or app.target_rpo_hours is None for app in applications):
            gaps.append("One or more critical applications is missing an RTO/RPO.")
        if not equipment:
            gaps.append("Critical equipment is missing.")
        if any(not item.redundancy for item in equipment):
            gaps.append("One or more critical equipment items lacks redundancy evidence.")
        if not suppliers:
            gaps.append("Supplier dependencies are missing.")
        if any(not supplier.backup_supplier for supplier in suppliers):
            gaps.append("One or more suppliers lacks backup supplier evidence.")
        return list(dict.fromkeys(gaps))

    def _first_dict(self, raw: dict[str, Any], *keys: str) -> dict[str, Any] | None:
        for key in keys:
            value = raw.get(key)
            if isinstance(value, dict):
                return value
        return None

    def _first_list(self, raw: dict[str, Any], *keys: str) -> list[dict[str, Any]]:
        for key in keys:
            value = raw.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
        return []

    def _string_list(self, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            return [clean_text(item) for item in value if clean_text(item)]
        text = clean_text(value)
        if not text:
            return []
        return [part.strip() for part in re.split(r"[;,]", text) if part.strip()]

    def _parse_int(self, value: Any) -> int | None:
        if value is None or value == "":
            return None
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            return int(value)
        match = re.search(r"\d+", str(value))
        return int(match.group(0)) if match else None

    def _normalize_key(self, key: str) -> str:
        return re.sub(r"[^a-z0-9]+", "", key.lower())
