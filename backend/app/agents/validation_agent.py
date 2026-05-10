from backend.app.schemas.intake import IntakeData
from backend.app.schemas.scoring import AssessmentResult


class ValidationAgent:
    name = "validation_agent"

    def run(self, intake: IntakeData, result: AssessmentResult, standards_context: list[dict[str, str]]) -> list[str]:
        issues: list[str] = []
        if not standards_context:
            issues.append("Standards source context was not retrieved; standards alignment should be reviewed.")
        if result.company_name != intake.profile.company_name:
            issues.append("Company name in result does not match intake.")
        forbidden = ["certified " + "iso " + "compliant", "official " + "certification"]
        text = result.model_dump_json().lower()
        for phrase in forbidden:
            if phrase in text:
                issues.append(f"Forbidden claim detected: {phrase}")
        return issues
