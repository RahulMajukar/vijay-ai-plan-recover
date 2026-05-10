from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class LLMService:
    use_mock: bool = True
    provider: str = "gemini"
    model: str = "gemini-1.5-pro"

    @classmethod
    def from_env(cls) -> "LLMService":
        return cls(
            use_mock=os.getenv("USE_MOCK_LLM", "true").strip().lower() in {"1", "true", "yes", "on"},
            provider=os.getenv("LLM_PROVIDER", "gemini"),
            model=os.getenv("GEMINI_MODEL", "gemini-1.5-pro"),
        )

    def generate_text(self, prompt: str) -> str:
        if self.use_mock:
            return self._mock_response(prompt)
        return self._gemini_response(prompt)

    def _mock_response(self, prompt: str) -> str:
        first_line = next((line.strip() for line in prompt.splitlines() if line.strip()), "")
        if first_line:
            return f"Mock LLM narrative generated deterministically for: {first_line[:140]}"
        return "Mock LLM narrative generated deterministically from supplied evidence."

    def _gemini_response(self, prompt: str) -> str:
        if self.provider.lower() not in {"gemini", "vertex", "vertex_ai", "google"}:
            raise RuntimeError(f"Unsupported LLM provider for local Phase 1: {self.provider}")
        try:
            import google.generativeai as genai  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "USE_MOCK_LLM=false requires an installed Gemini client package. "
                "Set USE_MOCK_LLM=true for fully local deterministic generation."
            ) from exc

        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is missing. Set USE_MOCK_LLM=true or provide Gemini credentials.")
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(self.model)
        response = model.generate_content(prompt)
        return getattr(response, "text", "") or ""
