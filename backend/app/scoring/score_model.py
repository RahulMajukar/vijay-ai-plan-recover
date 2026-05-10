from __future__ import annotations

import re
from pathlib import Path
from statistics import mean
from typing import Any

import yaml


def clamp(value: float, low: float = 0, high: float = 100) -> float:
    return max(low, min(high, value))


def normalize_impact(value: Any) -> int:
    if value is None:
        return 2
    if isinstance(value, (int, float)):
        return int(clamp(float(value), 1, 3))
    text = str(value).strip().lower()
    if "critical" in text or "severe" in text or "high" in text:
        return 3
    if "low" in text or "minor" in text:
        return 1
    return 2


def parse_hours(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).lower().strip()
    number_match = re.search(r"(\d+(?:\.\d+)?)", text)
    if not number_match:
        return None
    number = float(number_match.group(1))
    if "week" in text:
        return number * 24 * 7
    if "day" in text:
        return number * 24
    if "month" in text:
        return number * 24 * 30
    return number


def rto_urgency_score(hours: float | None) -> float:
    if hours is None:
        return 45
    if hours <= 4:
        return 100
    if hours <= 24:
        return 90
    if hours <= 72:
        return 75
    if hours <= 168:
        return 60
    if hours <= 336:
        return 45
    return 30


def control_maturity(text: Any) -> float:
    if text is None:
        return 35
    value = str(text).strip().lower()
    if not value or value in {"none", "n/a", "na", "no"}:
        return 30
    strong_markers = ["documented", "tested", "alternate", "redundant", "cloud", "daily", "hourly", "backup supplier"]
    partial_markers = ["manual", "partial", "weekly", "local", "manager", "remote"]
    if any(marker in value for marker in strong_markers):
        return 92
    if any(marker in value for marker in partial_markers):
        return 72
    return 60


def band_for_score(score: float) -> str:
    if score >= 90:
        return "Strong / carrier-ready"
    if score >= 75:
        return "Good / discount-supporting with minor gaps"
    if score >= 60:
        return "Moderate / improvement required"
    if score >= 40:
        return "Weak / material gaps"
    return "High risk / not carrier-ready"


def risk_level(score: float) -> str:
    if score >= 90:
        return "Low residual risk"
    if score >= 75:
        return "Controlled residual risk"
    if score >= 60:
        return "Moderate residual risk"
    if score >= 40:
        return "Elevated residual risk"
    return "High residual risk"


def residual_risk(likelihood: int, impact: int, maturity: float) -> float:
    if maturity >= 85:
        adjustment = 0.6
    elif maturity >= 60:
        adjustment = 0.8
    else:
        adjustment = 1.0
    return round(likelihood * impact * adjustment * 4, 2)


def readiness_from_components(impact: int, urgency: float, maturity: float, gap_count: int = 0) -> float:
    normalized_risk = (impact / 3) * (urgency / 100) * 55
    control_bonus = maturity * 0.45
    gap_penalty = min(gap_count * 5, 25)
    return round(clamp(100 - normalized_risk + control_bonus - gap_penalty), 2)


def average(values: list[float], default: float = 60) -> float:
    return round(mean(values), 2) if values else default


def load_rules() -> dict[str, Any]:
    path = Path(__file__).with_name("score_rules.yaml")
    return yaml.safe_load(path.read_text(encoding="utf-8"))
