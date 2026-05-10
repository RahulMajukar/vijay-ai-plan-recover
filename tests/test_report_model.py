from backend.schemas.report_model import (
    CompanyProfile,
    EssentialsData,
    EvidencePackageReportModel,
    PillarScore,
    ReportSection,
)


def test_report_model_accepts_required_phase1_sections():
    pillar = PillarScore(
        pillar="Business",
        score=82,
        band="Good / discount-supporting with minor gaps",
        explanation="Business risk posture supports underwriting discussions.",
        insurance_line="Business Interruption",
        why_carrier_cares="Carrier cares about recovery duration.",
        evidence_generated="Critical process evidence generated.",
        next_action="Attach procedures.",
    )
    report = EvidencePackageReportModel(
        company_name="Model Test Co",
        generated_date="2026-05-09",
        request_note="This evidence package supports underwriting discussions.",
        executive_summary=ReportSection(title="Executive Summary", body="Summary"),
        business_profile=ReportSection(title="Business Profile", body="Profile"),
        program_overview=ReportSection(title="Program Overview", body="Program"),
        four_pillar_summary=[pillar],
        overall_readiness_score=82,
        disruption_likelihood_summary="Threat table populated.",
        loss_size_duration_summary="Loss size and duration populated.",
        operational_discipline_summary="Operational discipline populated.",
        standards_alignment=[],
        risk_registry=[],
        gaps_and_recommendations=[],
        insurance_relevance=[],
        premium_discount_support_narrative="Premium discount support narrative.",
    )

    assert report.company_name == "Model Test Co"
    assert report.four_pillar_summary[0].pillar == "Business"


def test_essentials_model_keeps_selected_client_name():
    essentials = EssentialsData(client_id="client_x", profile=CompanyProfile(company_name="Client X LLC"))

    assert essentials.profile.company_name == "Client X LLC"
