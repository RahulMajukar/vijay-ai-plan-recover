from backend.app.schemas.scoring import AssessmentResult
from backend.app.services.llm_service import LLMService


class UnderwritingAgent:
    name = "underwriting_agent"

    def __init__(self, llm_service: LLMService | None = None):
        self.llm_service = llm_service

    def run(self, result: AssessmentResult) -> str:
        context = result.model_dump()
        prompt = (
            "Write an insurance-carrier-friendly underwriting summary for an InsuraCast evidence package. "
            "Use the deterministic scores exactly as supplied. Explain how a high Facility Score supports a "
            "Property Insurance premium reduction narrative, how a high Employee Score supports a Workers' "
            "Compensation premium reduction narrative, and how Business and Cyber scores strengthen risk posture. "
            "State that the output supports underwriting discussions and does not promise any discount or certification."
        )
        if self.llm_service:
            narrative = self.llm_service.generate_text(prompt, context)
        else:
            narrative = result.underwriting_summary

        required_guardrail = (
            " This evidence package supports underwriting discussions and a premium discount support narrative; "
            "it does not promise premium reduction and is not a certification."
        )
        if "guarantee" not in narrative.lower() and "certification" not in narrative.lower():
            narrative = f"{narrative}{required_guardrail}"
        return narrative
