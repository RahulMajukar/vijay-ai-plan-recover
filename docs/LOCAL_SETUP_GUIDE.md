# Local Setup Guide

This Phase 1 workflow generates a client-specific InsuraCast evidence package locally. The main output is a carrier-facing DOCX report that supports underwriting discussions and a premium discount support narrative.

## 1. Open Project In VS Code

Open the `insuracast-bcp` project folder in VS Code.

## 2. Create Virtual Environment

Windows:

```powershell
python -m venv .venv
.venv\Scripts\activate
```

Mac/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

## 3. Install Dependencies

```bash
pip install -r requirements.txt
```

## 4. Confirm Required Files Exist

Confirm these files exist:

```text
data/standards/ISO 22301 Unique Knowledge Base.docx
data/standards/DRI 10 Professional Practices Unique Knowledge Base.docx
data/templates/Report - InsuraCast Evidence Package.docx
data/samples/Plan and Recover BCP Data Options.xlsx
```

## 5. Add Client JSON

Add the selected client Essentials JSON here:

```text
data/clients/client_001/essentials.json
```

## 6. Run Report Generation

```bash
python -m backend.run_generate_report --client-json data/clients/client_001/essentials.json --output-dir output/client_001
```

## 7. Open Output

Primary report:

```text
output/client_001/insuracast_evidence_package.docx
```

Scoring dashboard:

```text
output/client_001/scoring_dashboard.html
```

The command also writes:

```text
output/client_001/insuracast_evidence_package.html
output/client_001/scoring_summary.json
output/client_001/risk_registry.json
output/client_001/yellow_highlight_inventory.json
backend/report_template_analysis/yellow_highlight_inventory.json
```

## Mock LLM Mode

By default, `.env.example` sets:

```text
USE_MOCK_LLM=true
```

With mock mode enabled, no external LLM API call is made. Numeric scores are always deterministic Python calculations, not LLM output.
