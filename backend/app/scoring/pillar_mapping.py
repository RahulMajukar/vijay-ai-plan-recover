PILLARS = ["Business", "Facility", "Employee", "Cyber"]

INSURANCE_LINE_BY_PILLAR = {
    "Business": "Business Interruption",
    "Facility": "Property",
    "Employee": "Workers Comp",
    "Cyber": "Cyber",
}

PROCESS_KEYWORDS = {
    "Business": ["billing", "finance", "patient", "operations", "claims", "sales", "service", "process"],
    "Facility": ["facility", "equipment", "site", "workplace", "power", "utility", "clinic", "office"],
    "Employee": ["staff", "employee", "safety", "communications", "hr", "incident", "team"],
    "Cyber": ["ehr", "application", "data", "internet", "system", "backup", "it", "cyber"],
}


def infer_pillar(text: str | None) -> str:
    value = (text or "").lower()
    scores = {
        pillar: sum(1 for word in words if word in value)
        for pillar, words in PROCESS_KEYWORDS.items()
    }
    return max(scores, key=scores.get) if max(scores.values()) > 0 else "Business"
