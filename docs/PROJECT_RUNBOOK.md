# InsuraCast Project Runbook

This runbook explains how the InsuraCast / Plan & Recover BCP codebase works, how the local Phase 1 evidence-package generator runs, how agents and LLM calls are wired, how deterministic scoring is calculated, how to test the project, and how to deploy the current API path to Google Cloud Run.

The immediate Phase 1 business outcome is local generation of a carrier-facing InsuraCast evidence package from a selected client Essentials JSON, ISO/DRI source documents, Excel BCP options, and the Word report template. The report supports underwriting discussions and provides a premium discount support narrative. It must not promise a discount or claim ISO certification unless the input evidence explicitly proves it.

## 1. Primary Phase 1 Workflow

Run this from the project root:

```powershell
cd D:\Plan&Recover\Project-folder\insuracast-bcp
.\.venv\Scripts\python.exe -m backend.run_generate_report --client-json data/clients/client_001/essentials.json --output-dir output/client_001
```

Using `.\.venv\Scripts\python.exe` avoids the Windows PowerShell script execution-policy issue that can block `Activate.ps1`.

The main local pipeline is:

```text
Essentials JSON
  + ISO DOCX
  + DRI DOCX
  + Excel BCP scoring/options workbook
  + InsuraCast Word template with yellow highlights
      -> input parsing
      -> yellow highlight inventory
      -> deterministic scoring
      -> report-agent content generation
      -> DOCX, HTML, dashboard, JSON outputs
```

Expected outputs:

```text
output/client_001/insuracast_evidence_package.docx
output/client_001/insuracast_evidence_package.html
output/client_001/scoring_dashboard.html
output/client_001/scoring_summary.json
output/client_001/risk_registry.json
output/client_001/yellow_highlight_inventory.json
backend/report_template_analysis/yellow_highlight_inventory.json
```

The DOCX report is the primary business deliverable. The dashboard is the second deliverable.

## 2. Required Input Files

These files must exist before running local generation:

```text
data/standards/ISO 22301 Unique Knowledge Base.docx
data/standards/DRI 10 Professional Practices Unique Knowledge Base.docx
data/templates/Report - InsuraCast Evidence Package.docx
data/samples/Plan and Recover BCP Data Options.xlsx
data/clients/client_001/essentials.json
```

For another client, place a different Essentials JSON under a different client folder, for example:

```text
data/clients/client_002/essentials.json
```

Then run:

```powershell
.\.venv\Scripts\python.exe -m backend.run_generate_report --client-json data/clients/client_002/essentials.json --output-dir output/client_002
```

Each client must have its own output folder. Client 002 should write to `output/client_002`, not `output/client_001`.

## 3. Main Local Entry Point

File:

```text
backend/run_generate_report.py
```

This is the Phase 1 root command. It performs the local report-generation workflow in this order:

1. Loads `.env`.
2. Resolves the selected client JSON, standards DOCX files, Excel workbook, Word template, and output folder.
3. Scans the Word template for yellow-highlighted content.
4. Writes yellow-highlight inventory JSON to the backend analysis folder and the client output folder.
5. Parses the selected Essentials JSON.
6. Parses the Excel BCP options workbook.
7. Loads ISO/DRI context.
8. Runs deterministic scoring.
9. Runs the Phase 1 report agent.
10. Renders the DOCX report.
11. Renders the HTML report.
12. Renders the scoring dashboard.
13. Writes scoring and risk registry JSON files.
14. Prints all generated file locations.

This command does not require Cloud Run, authentication, SaaS UI, or a real LLM key when `USE_MOCK_LLM=true`.

## 4. Key Phase 1 Modules

`backend/services/input_parser.py`

Loads the Essentials JSON and Excel workbook. It normalizes company profile, team members, critical processes, applications/data, equipment, suppliers, RTO/RPO values, backup methods, redundancy evidence, and missing-data gaps. It uses `openpyxl` for Excel parsing.

`backend/services/report_template_scanner.py`

Scans the DOCX template with `python-docx`, finds yellow or bright-green highlighted paragraphs/runs/table cells, and creates the highlight inventory with section name, location, original highlighted text, replacement type, source data needed, and generation method.

`backend/services/scoring_service.py`

Calculates all numeric scores deterministically in Python. This is the source of truth for Business, Facility, Employee, Cyber, overall readiness, threat residual risk, top risks, top gaps, and insurance relevance.

`backend/services/standards_context_service.py`

Reads the ISO and DRI DOCX files, extracts text, detects topic presence, and produces fixed standards-alignment mappings. It uses ISO/DRI as grounding context and does not copy large standard sections into the report.

`backend/agents/insuracast_report_agent.py`

Builds the structured report model from parsed inputs, scoring output, standards context, and yellow-highlight inventory. It writes carrier-facing narrative while keeping missing information under Gaps / To-Be-Defined.

`backend/services/docx_report_renderer.py`

Preserves the original Word template and replaces only yellow-highlighted content. It clears highlights, replaces `[DISPLAY NAME OF COMPANY]` and `[DISPLAY DATE PLAN WAS GENERATED]`, fills highlighted threat tables, and keeps non-highlighted template content, logo, and formatting as much as possible.

`backend/services/dashboard_renderer.py`

Creates `scoring_dashboard.html` with score cards, overall score, bar chart, heatmap, top risks, improvement actions, insurance relevance, critical-process RTOs, and application RTO/RPO rows.

`backend/schemas/report_model.py`

Defines the Pydantic data models for parsed input, scoring, risk registry, gaps, standards alignment, yellow highlight inventory, and the final evidence package report model.

## 5. Phase 1 Report Agent

File:

```text
backend/agents/insuracast_report_agent.py
```

The Phase 1 report agent is the main local content-generation layer. It is not an autonomous cloud agent. It is a deterministic Python class that creates the report model used by DOCX and HTML rendering.

Main input objects:

```text
EssentialsData
ScoringSummary
StandardsContext
YellowHighlightInventory
```

Main output object:

```text
EvidencePackageReportModel
```

What it generates:

- Request note.
- Executive summary.
- Business profile.
- Program overview.
- Disruption likelihood summary.
- Loss size and duration summary.
- Operational discipline summary.
- Underwriter insights.
- Critical process lines.
- Application RTO/RPO lines.
- Downtime curve lines.
- Restoration driver lines.
- Premium discount support narrative.

Important behavior:

- Uses the actual company name from the selected Essentials JSON.
- Uses actual industry, services, employees, operating hours, contacts, critical processes, applications, equipment, suppliers, RTOs, RPOs, backups, and redundancy evidence.
- Uses scoring output for numeric values.
- Uses ISO/DRI only for standards grounding.
- Does not invent facts.
- Puts missing items under Gaps / To-Be-Defined.
- Does not guarantee a premium discount.
- Does not claim ISO certification or official certification.

## 6. Root Agent And API Agents

There are two agent paths in the repo. They are related, but they serve different needs.

### Phase 1 Local Agent

```text
backend/agents/insuracast_report_agent.py
```

This is the active local report agent used by:

```text
backend/run_generate_report.py
```

Use this path first for Phase 1 report generation.

### API / ADK-Compatible Root Agent

```text
backend/app/agents/agent.py
```

This file defines:

```text
run_insuracast_assessment(...)
root_agent
```

`run_insuracast_assessment` is a tool wrapper. It resolves input paths, creates the local repository and orchestrator, runs the assessment, and returns structured output.

`root_agent` tries to use Google ADK if available:

```text
google.adk.agents.llm_agent.Agent
```

If Google ADK is not installed, it falls back to a local `LocalRootAgent` class with the same tool list. This keeps local development working without ADK.

Root-agent guardrails:

- Numeric scores must come from deterministic scoring.
- Do not invent facts.
- Use supplied JSON, Excel-derived data, and ISO/DRI context.
- Put missing items under Gaps / To-Be-Defined.
- Never promise a premium reduction.
- Never claim certification.

### API Orchestrator Agent

```text
backend/app/agents/orchestrator_agent.py
```

This is used by the FastAPI app and the ADK wrapper. It wires together:

- `IntakeAgent`: parses Essentials JSON into API intake models.
- `StandardsRetrievalAgent`: ingests/retrieves ISO/DRI context.
- `BIAScoringAgent`: runs deterministic scoring for the API path.
- `RiskRegistryAgent`: returns the generated risk registry.
- `UnderwritingAgent`: creates underwriting narrative using mock or Vertex LLM service.
- `ValidationAgent`: checks company-name consistency, standards context, and forbidden claims.
- `EvidenceReportAgent`: generates API-path report artifacts.
- `GraphRAGService`: writes a graph-style evidence artifact for the API path.

The API path is useful for Cloud Run and UI/API workflows, but the current Phase 1 business deliverable is still the local CLI report generator.

## 7. LLM Call Behavior

There are two LLM service files.

### Phase 1 Local LLM Abstraction

```text
backend/services/llm_service.py
```

Environment variables:

```text
USE_MOCK_LLM=true
LLM_PROVIDER=gemini
GEMINI_MODEL=gemini-1.5-pro
GEMINI_API_KEY=
```

When `USE_MOCK_LLM=true`:

- No external API call is made.
- Output is deterministic.
- Numeric scoring still comes from Python.

When `USE_MOCK_LLM=false`:

- The local abstraction can call Gemini through `google-generativeai` using `GEMINI_API_KEY`.
- Numeric scoring still cannot come from the LLM.

Current Phase 1 note: the local report agent returns deterministic premium narrative text even when mock mode is false. This is intentional for repeatability. If you run the same inputs multiple times, you should get the same report content and the same scores.

### API / Cloud LLM Abstraction

```text
backend/app/services/llm_service.py
```

This path uses:

```text
LLM_PROVIDER=mock
```

by default. If `LLM_PROVIDER=vertex`, it calls Vertex AI Gemini through:

```text
vertexai.generative_models.GenerativeModel
```

The API LLM service prepends a grounding instruction:

```text
Do not invent facts. Use only supplied JSON, Excel-derived data, and retrieved ISO/DRI context.
If missing, put under Gaps / To-Be-Defined.
```

If Vertex AI is unavailable or credentials are missing, the API path falls back to a mock grounded summary.

## 8. Deterministic Scoring Runbook

Primary scoring file:

```text
backend/services/scoring_service.py
```

The local scoring engine is deterministic. It does not use LLM calls for any numeric value.

### 8.1 Overall Scoring Flow

`ScoringService.score()` runs:

1. `_score_processes(...)`
2. `_score_pillars(...)`
3. `_build_risk_registry(...)`
4. `_gap_recommendations(...)`
5. `_insurance_relevance(...)`

It returns:

```text
ScoringSummary
list[RiskRegistryItem]
```

### 8.2 Excel Matching

Each critical process from the Essentials JSON is matched to the closest Excel BCP option using token overlap from:

```text
Department
Critical process
Short Description
```

Exact contained process-name matches receive extra weight. If no useful match exists, the process still scores, but receives a gap penalty.

### 8.3 Impact Score

The process impact score is the maximum of:

```text
Essentials JSON process criticality
Excel Financial Impact
Excel Compliance / Regulatory Impact
Excel Employee Health & Safety Impact
Excel Operational Impact
Excel Reputation Impact
```

Text values are normalized as:

```text
critical / severe / high -> 5
medium / moderate        -> 3
low / minor              -> 2
blank                    -> 2 for Excel fields, 3 for unknown criticality
```

Numeric Excel values are normalized into the 1-5 range.

### 8.4 RTO Urgency

RTO values are parsed into hours. The urgency scale is:

```text
missing RTO -> 3
<= 4 hours  -> 5
<= 1 day    -> 4
<= 3 days   -> 3
<= 1 week   -> 2
> 1 week    -> 1
```

Shorter RTOs create higher urgency because the process has less tolerance for downtime.

### 8.5 Control Maturity

For process-level scoring, the engine reviews Excel recovery strategies for:

```text
Loss of Workplace
Loss of Information Technology
Loss of People
Loss of Critical Third Party / Supplier
```

Control maturity:

```text
Strong  -> all four strategy areas present and strong control markers exist
Partial -> at least two strategy areas present, or process has documented RTO and owner
Weak    -> strategy evidence is missing or too thin
```

Strong control markers include practical evidence words such as:

```text
backup, alternate, secondary, cross-train, remote, vendor, daily,
document, restore, redundancy, spare, fallback, SLA, snapshot, sync, manual
```

For suppliers, equipment, and applications, blank or `none/no/n/a` control text is Weak, text with strong markers is Strong, and other non-empty control text is Partial.

### 8.6 Residual Threat Risk Score

Residual risk is calculated as:

```text
risk_score = likelihood * impact * control_factor * 4
```

Control factor:

```text
Strong  -> 0.6
Partial -> 0.8
Weak    -> 1.0
```

If controls are weak or To-Be-Defined, the residual score is capped at 95. This avoids the misleading display of `Risk score = 100` when controls are missing, while still preserving a high residual risk signal.

### 8.7 Process Readiness

Process readiness is calculated as:

```text
readiness = 100 - residual_risk + control_bonus - gap_penalty
```

Control bonus:

```text
Strong  -> +8
Partial -> +3
Weak    -> +0
```

Gap penalties:

```text
missing process RTO -> -5
no Excel match      -> -5
```

All scores are clamped between 0 and 100.

### 8.8 Four-Pillar Scores

The four pillar scores are weighted from client evidence and Excel recovery-strategy evidence.

Business:

```text
Business = process_avg * 0.65
         + supplier_score * 0.25
         + Excel strategy component * 0.10
         - gap penalties
```

Facility:

```text
Facility = equipment_score * 0.50
         + workplace_strategy * 0.30
         + process_avg * 0.20
         - gap penalties
```

Employee:

```text
Employee = team_score * 0.55
         + people_strategy * 0.30
         + process_avg * 0.15
         - gap penalties
```

Cyber:

```text
Cyber = application_score * 0.55
      + IT_strategy * 0.30
      + process_avg * 0.15
      - gap penalties
```

The overall readiness score is the average of Business, Facility, Employee, and Cyber.

### 8.9 Score Bands

```text
90-100 = Strong / carrier-ready
75-89  = Good / discount-supporting with minor gaps
60-74  = Moderate / improvement required
40-59  = Weak / material gaps
0-39   = High risk / not carrier-ready
```

### 8.10 Top Risks, Gaps, And Insurance Relevance

Top risks are sorted by residual risk score in descending order. Risk rows include:

```text
risk/threat
pillar
likelihood
impact
controls
control factor
residual risk score
potential loss drivers
underwriter insight
insurance relevance
recommended mitigation
```

Top gaps come from:

- Missing Essentials JSON fields.
- Missing RTO/RPO values.
- Missing backup evidence.
- Missing supplier alternatives.
- Missing equipment redundancy.
- Missing team alternates.
- Missing exercise/testing evidence.
- Missing executive attestation.
- Missing financial loss assumptions.

Insurance relevance maps pillars to carrier-facing lines:

```text
Business -> Business Interruption and Contingent Business Interruption
Facility -> Property and Business Interruption
Employee -> Workers Compensation and operational resilience review
Cyber    -> Cyber and technology outage underwriting
```

## 9. Word Template Replacement Behavior

Template:

```text
data/templates/Report - InsuraCast Evidence Package.docx
```

The renderer is intentionally template-preserving:

- It scans yellow-highlighted content.
- It replaces only the highlighted content.
- It clears yellow highlights after replacement.
- It preserves non-highlighted text, logo, and existing template content.
- It replaces split Word XML placeholders:
  - `[DISPLAY NAME OF COMPANY]`
  - `[DISPLAY DATE PLAN WAS GENERATED]`

If output still shows yellow highlights, inspect:

```text
output/client_001/yellow_highlight_inventory.json
backend/report_template_analysis/yellow_highlight_inventory.json
```

If the DOCX is open in Word during generation, close it and rerun the command.

## 10. Test Runbook

From the project root:

```powershell
cd D:\Plan&Recover\Project-folder\insuracast-bcp
.\.venv\Scripts\python.exe -m pytest tests -q
```

If dependencies are missing:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Tests verify:

- Yellow highlights are detected.
- The selected client name appears in generated report output.
- Old sample company names do not appear.
- Business, Facility, Employee, Cyber, and Overall scores exist.
- Threat table rows are generated.
- DOCX report is created.
- Dashboard HTML is created.
- Gaps are generated when data is missing.
- Different JSON files generate different company reports.
- Repeated scoring runs produce the same output.
- Missing controls do not show `Risk score = 100`.

Important test files:

```text
tests/test_yellow_highlight_scanner.py
tests/test_scoring_service.py
tests/test_report_model.py
tests/test_docx_report_generation.py
tests/test_multi_client_generation.py
```

## 11. Manual User Acceptance Checks

After generating a report, open:

```text
output/client_001/insuracast_evidence_package.docx
output/client_001/scoring_dashboard.html
```

Validate:

- Company name matches the selected Essentials JSON.
- Old sample company names are not visible.
- Yellow-highlighted placeholder content is gone.
- Business, Facility, Employee, Cyber, and Overall scores are visible.
- Executive Summary, Business Profile, and Program Overview read like carrier-facing underwriting support.
- Underwriter Insights are present and grounded.
- Disruption Likelihood includes likelihood, impact, controls, residual risk score, potential loss drivers, and underwriter insights.
- Loss Size and Duration uses actual process RTOs and application RTO/RPO values.
- Operational Discipline lists governance, plan, exercise/maintenance, and crisis decision-rights evidence or gaps.
- Standards Alignment maps to ISO 22301 and DRI Professional Practices without claiming certification.
- Risk Registry is populated.
- Gaps / To-Be-Defined is populated where evidence is missing.
- Premium discount support narrative is included but does not promise a discount.

## 12. FastAPI App Path

The optional API path lives under:

```text
backend/app/
```

Main API file:

```text
backend/app/main.py
```

Run locally:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8080
```

Main endpoints:

```text
GET  /healthz
POST /api/upload
POST /api/assess
GET  /api/assessment/{assessment_id}
GET  /api/assessment/{assessment_id}/dashboard
GET  /api/assessment/{assessment_id}/risk-registry
GET  /api/assessment/{assessment_id}/report/html
GET  /api/assessment/{assessment_id}/report/docx
GET  /api/assessment/{assessment_id}/report/pdf
```

The FastAPI path is what the existing Dockerfile deploys to Cloud Run. The Phase 1 local CLI is still the recommended workflow for producing local carrier-facing DOCX reports right now.

## 13. GCP Deployment Runbook

Current deployable service:

```text
Dockerfile -> uvicorn backend.app.main:app --host 0.0.0.0 --port 8080
```

This deploys the FastAPI API service, not the local CLI command. Cloud Run requires the service container to listen on the port provided by the `PORT` environment variable. The Dockerfile exposes and starts Uvicorn on port `8080`, which matches Cloud Run defaults.

Important production note: Cloud Run local filesystem writes are not durable. Google documents that data written to the container filesystem is in-memory and does not persist when the instance stops. For production, put uploaded client files and generated reports in Cloud Storage, and keep secrets in Secret Manager.

### 13.1 Recommended Order

1. Finish and validate Phase 1 local report generation.
2. Confirm `USE_MOCK_LLM=true` and `LLM_PROVIDER=mock` for repeatable demo deployments.
3. Deploy the current FastAPI API to Cloud Run.
4. Add Cloud Storage persistence before using Cloud Run as the durable production report store.
5. Add authentication before exposing real client data.

### 13.2 Deploy With Existing Script

Use Google Cloud Shell, Git Bash, or WSL because the script is Bash:

```bash
cd insuracast-bcp
PROJECT_ID=your-gcp-project-id REGION=us-central1 LLM_PROVIDER=mock ./deploy-cloudrun.sh
```

The script:

- Sets the active project.
- Enables Cloud Run, Cloud Build, Artifact Registry, Vertex AI, Cloud Storage, and Secret Manager APIs.
- Creates an Artifact Registry Docker repository if needed.
- Builds and pushes the Docker image through Cloud Build.
- Deploys `insuracast-bcp` to Cloud Run.
- Prints the deployed service URL.

Test:

```bash
curl https://YOUR-CLOUD-RUN-URL/healthz
```

### 13.3 Manual Docker Build And Deploy

Set project and region:

```bash
gcloud auth login
gcloud config set project PROJECT_ID
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com
```

Create Artifact Registry repository:

```bash
gcloud artifacts repositories create insuracast \
  --repository-format=docker \
  --location=us-central1 \
  --description="InsuraCast containers"
```

Build and push:

```bash
gcloud builds submit \
  --tag us-central1-docker.pkg.dev/PROJECT_ID/insuracast/insuracast-bcp:latest
```

Deploy to Cloud Run:

```bash
gcloud run deploy insuracast-bcp \
  --image us-central1-docker.pkg.dev/PROJECT_ID/insuracast/insuracast-bcp:latest \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars ENVIRONMENT=cloud,LLM_PROVIDER=mock,USE_MOCK_LLM=true
```

For real client data, avoid `--allow-unauthenticated` until authentication is in place.

### 13.4 Deploy From Source Alternative

Cloud Run also supports source deployment:

```bash
gcloud run deploy insuracast-bcp \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars ENVIRONMENT=cloud,LLM_PROVIDER=mock,USE_MOCK_LLM=true
```

Because this repo has a Dockerfile, source deployment will use the Dockerfile build path.

### 13.5 Real LLM On GCP

For the current API path, set:

```text
LLM_PROVIDER=vertex
GCP_PROJECT_ID=PROJECT_ID
GCP_LOCATION=us-central1
VERTEX_MODEL=gemini-1.5-pro
```

Deploy update:

```bash
gcloud run services update insuracast-bcp \
  --region us-central1 \
  --set-env-vars LLM_PROVIDER=vertex,GCP_PROJECT_ID=PROJECT_ID,GCP_LOCATION=us-central1,VERTEX_MODEL=gemini-1.5-pro
```

For the Phase 1 local Gemini abstraction, use `GEMINI_API_KEY` only if `USE_MOCK_LLM=false`. Do not put API keys in source code. Store API keys in Secret Manager and expose them to Cloud Run as secrets.

Example:

```bash
echo -n "YOUR_GEMINI_API_KEY" | gcloud secrets create gemini-api-key --data-file=-

gcloud run services update insuracast-bcp \
  --region us-central1 \
  --set-secrets GEMINI_API_KEY=gemini-api-key:latest \
  --set-env-vars USE_MOCK_LLM=false,LLM_PROVIDER=gemini
```

### 13.6 Cloud Run Job Option For Future Phase 1 Batch Generation

The local CLI can eventually run as a Cloud Run Job, but it currently expects local file paths. Before using it as a production job, add a durable cloud input/output layer:

- Read Essentials JSON, standards DOCX, Excel workbook, and template from Cloud Storage.
- Write DOCX, HTML, dashboard, scoring JSON, risk registry JSON, and highlight inventory to Cloud Storage.
- Keep temporary files under `/tmp`.
- Store secrets in Secret Manager.
- Use a per-client output prefix such as `gs://bucket/output/client_002/`.

Until that cloud storage layer is added, use local generation for carrier-facing DOCX output.

## 14. GCP References

Official Google Cloud references used for this deployment runbook:

- Cloud Run deploy from source: https://cloud.google.com/run/docs/deploying-source-code
- Cloud Run deploy container images: https://cloud.google.com/run/docs/deploying
- Cloud Build Docker builds: https://cloud.google.com/build/docs/building/build-containers
- Cloud Run environment variables: https://cloud.google.com/run/docs/configuring/services/environment-variables
- Cloud Run secrets: https://cloud.google.com/run/docs/configuring/services/secrets
- Cloud Run container runtime contract and filesystem behavior: https://cloud.google.com/run/docs/container-contract

## 15. Operating Rules

- Treat the Essentials JSON as the source of truth for client-specific facts.
- Do not hardcode a sample company into report generation.
- Keep `USE_MOCK_LLM=true` for repeatable local report generation.
- Never use an LLM for numeric scoring.
- Put missing facts under Gaps / To-Be-Defined.
- Use the wording "supports underwriting discussions", "evidence package", "risk posture", and "premium discount support narrative".
- Do not use "guaranteed discount", "ISO certified", or "official certification" unless supplied evidence proves it.
- Use one output folder per client.
- Close the DOCX before rerunning generation if Word has it open.
