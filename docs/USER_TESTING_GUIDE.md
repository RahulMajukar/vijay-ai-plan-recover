# User Testing Guide

Use this guide after running:

```bash
python -m backend.run_generate_report --client-json data/clients/client_001/essentials.json --output-dir output/client_001
```

## Validate The DOCX Report

Open:

```text
output/client_001/insuracast_evidence_package.docx
```

Check:

- The company name matches the selected Essentials JSON.
- Old sample company text is removed.
- Yellow-highlighted template content has been replaced.
- Business, Facility, Employee, and Cyber scores are present.
- The report includes underwriter insights.
- The report includes a Gaps / To-Be-Defined section.
- The report includes a populated risk registry.
- The report is carrier-facing and says it supports underwriting discussions.
- The report uses the phrases evidence package, risk posture, and premium discount support narrative.
- The report does not promise a discount.
- The report does not claim ISO certification.

## Validate The Dashboard

Open:

```text
output/client_001/scoring_dashboard.html
```

Check:

- Four score cards are present: Business, Facility, Employee, Cyber.
- Overall readiness score is present.
- Four-pillar bar chart is present.
- Risk heatmap is present.
- Top 5 risks table is populated.
- Top 5 improvement actions are populated.
- Insurance relevance table is populated.
- Recovery readiness section includes critical processes by RTO and applications by RTO/RPO.

## Validate JSON Outputs

Open:

```text
output/client_001/scoring_summary.json
output/client_001/risk_registry.json
output/client_001/yellow_highlight_inventory.json
```

Check:

- `scoring_summary.json` contains Business, Facility, Employee, Cyber, and Overall scores.
- `risk_registry.json` contains rows with risk/threat, pillar, likelihood, impact, controls, residual risk score, insurance relevance, and recommended mitigation.
- `yellow_highlight_inventory.json` lists highlighted paragraphs and table cells from the DOCX template.

## Troubleshooting

If dependency error:

```bash
pip install -r requirements.txt
```

If JSON error:

- Validate the Essentials JSON syntax.
- Confirm the file exists at the path passed to `--client-json`.

If Excel error:

- Confirm the workbook exists at `data/samples/Plan and Recover BCP Data Options.xlsx`.
- Confirm the sheet contains columns such as Department, Critical process, Financial Impact, Recovery Time Objective, and recovery strategy columns.

If DOCX error:

- Confirm the template exists at `data/templates/Report - InsuraCast Evidence Package.docx`.
- Confirm the standards files exist under `data/standards/`.

If output is blank:

- Check `output/client_001/yellow_highlight_inventory.json`.
- Check `backend/report_template_analysis/yellow_highlight_inventory.json`.
- Confirm the template contains yellow-highlighted content.

If LLM key is missing:

- Set `USE_MOCK_LLM=true` in `.env`.
- Re-run the local generation command.
