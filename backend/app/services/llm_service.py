from __future__ import annotations

from backend.app.config import Settings


GROUNDING_INSTRUCTION = (
    "Do not invent facts. Use only supplied JSON, Excel-derived data, and retrieved ISO/DRI context. "
    "If missing, put under Gaps / To-Be-Defined."
)


class LLMService:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def generate(self, prompt: str, context: dict) -> str:
        return self.generate_text(prompt, context)

    def generate_text(self, prompt: str, context: dict) -> str:
        if self.settings.llm_provider.lower() == "vertex":
            return self._generate_vertex(prompt, context)
        return self._generate_mock(prompt, context)

    def _generate_vertex(self, prompt: str, context: dict) -> str:
        try:
            import vertexai
            from vertexai.generative_models import GenerativeModel

            vertexai.init(project=self.settings.gcp_project_id, location=self.settings.gcp_location)
            model = GenerativeModel(self.settings.vertex_model)
            response = model.generate_content(f"{GROUNDING_INSTRUCTION}\n\n{prompt}\n\nContext:\n{context}")
            return response.text
        except Exception as exc:  # pragma: no cover - depends on cloud credentials
            return f"Vertex AI generation unavailable; local grounded summary used. Reason: {exc}\n\n{self._generate_mock(prompt, context)}"

    def _generate_mock(self, prompt: str, context: dict) -> str:
        company = context.get("company_name", "the company")
        overall = context.get("overall_readiness_score", "not scored")
        risk_level = context.get("risk_level_label", "not classified")
        gaps = context.get("top_gaps", [])
        gap_text = "; ".join(gaps[:5]) if gaps else "No material gaps were identified from the supplied evidence."
        pillars = {item.get("pillar"): item.get("score") for item in context.get("pillar_scores", []) if isinstance(item, dict)}
        facility = pillars.get("Facility", "not scored")
        employee = pillars.get("Employee", "not scored")
        business = pillars.get("Business", "not scored")
        cyber = pillars.get("Cyber", "not scored")
        return (
            f"{company} has an overall readiness score of {overall}, indicating {risk_level}. "
            "This evidence package supports underwriting discussions by connecting business continuity controls, "
            "recovery objectives, risk registry items, and ISO/DRI-aligned evidence. "
            f"The Facility Score of {facility} supports a Property Insurance premium reduction narrative when "
            "alternate workplace, equipment, utility, and safety controls are documented. "
            f"The Employee Score of {employee} supports a Workers' Compensation premium reduction narrative when "
            "role coverage, safety communications, and incident response responsibilities are evidenced. "
            f"Business ({business}) and Cyber ({cyber}) scores strengthen the overall risk posture and carrier confidence. "
            "It is not a certification and makes no promise of premium reduction. "
            f"Gaps / To-Be-Defined: {gap_text}"
        )
