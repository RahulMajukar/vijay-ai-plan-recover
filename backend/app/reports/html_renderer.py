from __future__ import annotations

from pathlib import Path

from jinja2 import Template

from backend.app.schemas.intake import IntakeData
from backend.app.schemas.scoring import AssessmentResult


HTML_TEMPLATE = """<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>InsuraCast Evidence Package - {{ result.company_name }}</title>
  <style>
    body { font-family: Arial, sans-serif; color: #172033; margin: 40px; line-height: 1.45; }
    h1, h2 { color: #123c69; }
    .scores { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
    .card { border: 1px solid #d8dee9; border-radius: 8px; padding: 14px; }
    .score { font-size: 32px; font-weight: 700; }
    table { width: 100%; border-collapse: collapse; margin: 14px 0; }
    th, td { border: 1px solid #d8dee9; padding: 8px; vertical-align: top; }
    th { background: #eef4fb; text-align: left; }
    .note { background: #f7f9fc; border-left: 4px solid #2f80ed; padding: 12px; }
  </style>
</head>
<body>
  <h1>InsuraCast Evidence Package</h1>
  <p class="note">This package supports underwriting discussions and provides a premium discount support narrative. It is not certification and does not promise premium reduction.</p>
  <h2>Request Note for Insurance Discount Discussion</h2>
  <p>The insured is providing this evidence package to support underwriting discussions. The readiness score, risk registry, and standards alignment are not a certification or a promised premium reduction.</p>
  <h2>Executive Attestation</h2>
  <p>Executive review and attestation should be completed before carrier submission. Status: To-Be-Defined.</p>
  <h2>Business Profile</h2>
  <p><strong>{{ result.company_name }}</strong> | {{ intake.profile.industry or "Industry not supplied" }} | Employees: {{ intake.profile.employees_total or "TBD" }}</p>
  <p>{{ intake.profile.city or "City TBD" }}, {{ intake.profile.state or "State TBD" }} | Operating hours: {{ intake.profile.operating_hours or "TBD" }}</p>
  <h2>Program Overview</h2>
  <p>The submitted evidence produces an overall readiness score of {{ result.overall_readiness_score }} and a risk label of {{ result.risk_level_label }}. The package links Essentials data, Excel-derived BCP process evidence, and ISO/DRI context to underwriting-relevant indicators.</p>
  <h2>Four-Pillar Dashboard</h2>
  <div class="scores">
  {% for p in result.pillar_scores %}
    <div class="card"><div>{{ p.pillar }}</div><div class="score">{{ "%.0f"|format(p.score) }}</div><div>{{ p.band }}</div></div>
  {% endfor %}
  </div>
  <p><strong>Overall readiness score:</strong> {{ result.overall_readiness_score }} ({{ result.risk_level_label }})</p>
  <h2>Disruption Likelihood</h2>
  <p>{% if result.risk_registry %}The highest-ranked scenario is {{ result.risk_registry[0].risk }} with likelihood {{ result.risk_registry[0].likelihood }}, impact {{ result.risk_registry[0].impact }}, and residual risk score {{ result.risk_registry[0].residual_risk_score }}.{% else %}Disruption likelihood is To-Be-Defined until the risk registry is generated.{% endif %}</p>
  <h2>Loss Size and Duration</h2>
  <p>Quantified loss-size estimates require revenue, operating-day count, contribution margin, extra expense, and restoration-cost assumptions. If those are not supplied, the report treats financial severity as To-Be-Defined and uses process RTO, criticality, and dependency evidence for qualitative severity.</p>
  <h2>Operational Discipline</h2>
  <p>Operational discipline is evidenced by response roles, alternates, critical process inventories, application recovery targets, supplier contingencies, and documented gaps. Exercise/testing evidence and executive attestation should be confirmed before carrier submission.</p>
  <h2>Underwriter Insights</h2>
  <p>{{ result.underwriting_summary }}</p>
  <h2>Risk Registry</h2>
  <table><tr><th>Risk</th><th>Pillar</th><th>Likelihood</th><th>Impact</th><th>Residual</th><th>Mitigation</th><th>Insurance Relevance</th></tr>
  {% for r in result.risk_registry %}
    <tr><td>{{ r.risk }}</td><td>{{ r.pillar }}</td><td>{{ r.likelihood }}</td><td>{{ r.impact }}</td><td>{{ r.residual_risk_score }}</td><td>{{ r.recommended_mitigation }}</td><td>{{ r.insurance_relevance }}</td></tr>
  {% endfor %}
  </table>
  <h2>BIA Critical Process Profile</h2>
  <table><tr><th>Process</th><th>Pillar</th><th>Readiness</th><th>RTO Urgency</th><th>Control Maturity</th></tr>
  {% for p in result.process_scores %}
    <tr><td>{{ p.process }}</td><td>{{ p.pillar }}</td><td>{{ p.readiness_score }}</td><td>{{ p.rto_urgency }}</td><td>{{ p.control_maturity }}</td></tr>
  {% endfor %}
  </table>
  <h2>Standards Alignment</h2>
  <table><tr><th>Standard</th><th>Clause/Practice</th><th>Alignment</th></tr>
  {% for s in result.standards_alignment %}
    <tr><td>{{ s.standard }}</td><td>{{ s.clause }}</td><td>{{ s.alignment }}</td></tr>
  {% endfor %}
  </table>
  <h2>Gaps / To-Be-Defined</h2>
  <ul>{% for gap in result.top_gaps %}<li>{{ gap }}</li>{% endfor %}</ul>
  <h2>Prioritized Recommendations</h2>
  <ol>{% for rec in result.recommendations %}<li>{{ rec }}</li>{% endfor %}</ol>
  <h2>Insurance Discount Support Narrative</h2>
  <p>{{ result.underwriting_summary }}</p>
</body>
</html>"""


class HTMLRenderer:
    def render(self, intake: IntakeData, result: AssessmentResult, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        html = Template(HTML_TEMPLATE).render(intake=intake, result=result)
        output_path.write_text(html, encoding="utf-8")
        return output_path
