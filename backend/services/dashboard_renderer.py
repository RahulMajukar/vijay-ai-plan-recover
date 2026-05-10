from __future__ import annotations

from pathlib import Path

from jinja2 import Template

from backend.schemas.report_model import EssentialsData, RiskRegistryItem, ScoringSummary
from backend.services.input_parser import hours_label


class DashboardRenderer:
    def render(
        self,
        essentials: EssentialsData,
        scoring: ScoringSummary,
        risk_registry: list[RiskRegistryItem],
        output_path: Path | str,
    ) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        html = Template(DASHBOARD_TEMPLATE).render(
            essentials=essentials,
            scoring=scoring,
            risks=risk_registry,
            heatmap=self._heatmap(risk_registry),
            process_rows=self._process_rows(essentials),
            app_rows=self._application_rows(essentials),
        )
        path.write_text(html, encoding="utf-8")
        return path

    def _heatmap(self, risks: list[RiskRegistryItem]) -> list[dict[str, object]]:
        cells: list[dict[str, object]] = []
        for impact in range(5, 0, -1):
            for likelihood in range(1, 6):
                matched = [risk for risk in risks if risk.impact == impact and risk.likelihood == likelihood]
                max_score = max([risk.residual_risk_score for risk in matched], default=0)
                intensity = "low"
                if max_score >= 60:
                    intensity = "high"
                elif max_score >= 36:
                    intensity = "medium"
                cells.append(
                    {
                        "impact": impact,
                        "likelihood": likelihood,
                        "count": len(matched),
                        "score": max_score,
                        "intensity": intensity,
                        "label": ", ".join(risk.pillar for risk in matched[:3]),
                    }
                )
        return cells

    def _process_rows(self, essentials: EssentialsData) -> list[dict[str, str]]:
        return [
            {
                "process": item.process,
                "category": item.category or "To-Be-Defined",
                "rto": hours_label(item.target_rto_hours),
                "owner": item.owner_role or "To-Be-Defined",
            }
            for item in sorted(
                essentials.critical_processes,
                key=lambda process: process.target_rto_hours if process.target_rto_hours is not None else 999999,
            )
        ]

    def _application_rows(self, essentials: EssentialsData) -> list[dict[str, str]]:
        return [
            {
                "application": item.application,
                "rto": hours_label(item.target_rto_hours),
                "rpo": hours_label(item.target_rpo_hours),
                "backup": item.backup or "To-Be-Defined",
            }
            for item in sorted(
                essentials.applications,
                key=lambda app: app.target_rto_hours if app.target_rto_hours is not None else 999999,
            )
        ]


DASHBOARD_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>InsuraCast Scoring Dashboard - {{ scoring.company_name }}</title>
  <style>
    body { margin: 0; font-family: Arial, sans-serif; color: #172033; background: #f5f7fa; }
    main { max-width: 1220px; margin: 0 auto; padding: 30px 24px 64px; }
    h1 { margin: 0 0 4px; color: #16314f; }
    h2 { margin-top: 28px; color: #16314f; }
    .muted { color: #5b677a; }
    .grid { display: grid; grid-template-columns: repeat(4, minmax(150px, 1fr)); gap: 12px; margin: 18px 0; }
    .card { background: #fff; border: 1px solid #d9e0ea; border-radius: 8px; padding: 16px; }
    .score { font-size: 34px; font-weight: 700; color: #17324d; }
    .overall { display: inline-block; padding: 10px 14px; border-radius: 8px; background: #17324d; color: #fff; font-weight: 700; }
    table { width: 100%; border-collapse: collapse; background: #fff; margin: 12px 0 24px; font-size: 14px; }
    th, td { border: 1px solid #d9e0ea; padding: 8px; vertical-align: top; }
    th { background: #edf2f7; text-align: left; }
    .bars { background: #fff; border: 1px solid #d9e0ea; border-radius: 8px; padding: 16px; }
    .bar-row { display: grid; grid-template-columns: 110px 1fr 54px; align-items: center; gap: 10px; margin: 10px 0; }
    .track { height: 18px; background: #e8edf3; border-radius: 4px; overflow: hidden; }
    .fill { height: 18px; background: linear-gradient(90deg, #2d6cdf, #2ca58d); }
    .heatmap { display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; max-width: 620px; }
    .cell { min-height: 62px; border-radius: 6px; padding: 8px; border: 1px solid #d9e0ea; background: #fff; font-size: 13px; }
    .cell.low { background: #f3f8f2; }
    .cell.medium { background: #fff4d7; }
    .cell.high { background: #fde2dd; }
    .section-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
    @media (max-width: 800px) { .grid, .section-grid { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
<main>
  <h1>InsuraCast Scoring Dashboard</h1>
  <div class="muted">{{ scoring.company_name }} | Evidence package scoring summary</div>
  <p class="overall">Overall readiness score: {{ scoring.overall_readiness_score }} | {{ scoring.overall_band }}</p>

  <section class="grid">
    {% for score in scoring.pillar_scores %}
    <div class="card">
      <div>{{ score.pillar }}</div>
      <div class="score">{{ "%.0f"|format(score.score) }}</div>
      <div class="muted">{{ score.band }}</div>
    </div>
    {% endfor %}
  </section>

  <section class="bars">
    <h2>Four-Pillar Bar Chart</h2>
    {% for score in scoring.pillar_scores %}
    <div class="bar-row">
      <div>{{ score.pillar }}</div>
      <div class="track"><div class="fill" style="width: {{ score.score }}%;"></div></div>
      <div>{{ "%.0f"|format(score.score) }}</div>
    </div>
    {% endfor %}
  </section>

  <section class="section-grid">
    <div>
      <h2>Risk Heatmap</h2>
      <div class="heatmap">
        {% for cell in heatmap %}
        <div class="cell {{ cell.intensity }}">
          <strong>L{{ cell.likelihood }} / I{{ cell.impact }}</strong><br />
          {{ cell.count }} risk{% if cell.count != 1 %}s{% endif %}<br />
          <span class="muted">{{ cell.label }}</span>
        </div>
        {% endfor %}
      </div>
    </div>
    <div>
      <h2>Top 5 Risks</h2>
      <table>
        <tr><th>Risk</th><th>Pillar</th><th>L</th><th>I</th><th>Residual</th></tr>
        {% for risk in risks[:5] %}
        <tr><td>{{ risk.threat }}</td><td>{{ risk.pillar }}</td><td>{{ risk.likelihood }}</td><td>{{ risk.impact }}</td><td>{{ risk.residual_risk_score }}</td></tr>
        {% endfor %}
      </table>
    </div>
  </section>

  <h2>Top 5 Improvement Actions</h2>
  <table>
    <tr><th>Missing evidence</th><th>Why carrier cares</th><th>Recommended next action</th><th>Priority</th></tr>
    {% for gap in scoring.top_gaps[:5] %}
    <tr><td>{{ gap.missing_evidence }}</td><td>{{ gap.why_carrier_cares }}</td><td>{{ gap.recommended_next_action }}</td><td>{{ gap.priority }}</td></tr>
    {% endfor %}
  </table>

  <h2>Insurance Relevance</h2>
  <table>
    <tr><th>Pillar</th><th>Score</th><th>Insurance line</th><th>Why carrier cares</th><th>Evidence generated</th><th>Gap / next action</th></tr>
    {% for item in scoring.insurance_relevance %}
    <tr><td>{{ item.pillar }}</td><td>{{ item.score }}</td><td>{{ item.insurance_line }}</td><td>{{ item.why_carrier_cares }}</td><td>{{ item.evidence_generated }}</td><td>{{ item.gap_next_action }}</td></tr>
    {% endfor %}
  </table>

  <section class="section-grid">
    <div>
      <h2>Critical Processes by RTO</h2>
      <table>
        <tr><th>Process</th><th>Category</th><th>RTO</th><th>Owner</th></tr>
        {% for row in process_rows %}
        <tr><td>{{ row.process }}</td><td>{{ row.category }}</td><td>{{ row.rto }}</td><td>{{ row.owner }}</td></tr>
        {% endfor %}
      </table>
    </div>
    <div>
      <h2>Applications by RTO/RPO</h2>
      <table>
        <tr><th>Application</th><th>RTO</th><th>RPO</th><th>Backup</th></tr>
        {% for row in app_rows %}
        <tr><td>{{ row.application }}</td><td>{{ row.rto }}</td><td>{{ row.rpo }}</td><td>{{ row.backup }}</td></tr>
        {% endfor %}
      </table>
    </div>
  </section>
</main>
</body>
</html>
"""
