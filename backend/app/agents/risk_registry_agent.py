from backend.app.schemas.scoring import AssessmentResult, RiskRegistryItem


class RiskRegistryAgent:
    name = "risk_registry_agent"

    def run(self, result: AssessmentResult) -> list[RiskRegistryItem]:
        return result.risk_registry
