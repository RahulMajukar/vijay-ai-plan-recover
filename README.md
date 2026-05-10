# InsuraCast / Plan & Recover BCP Evidence Package MVP

InsuraCast helps small and medium businesses turn continuity evidence into an insurance-aligned Business Continuity / Disaster Recovery evidence package. The MVP ingests an Essentials JSON file, ISO/DRI DOCX knowledge bases, BCP process options from Excel, and a DOCX report template, then generates deterministic readiness scores, risk registry, standards alignment, underwriter narrative, and HTML/DOCX/PDF reports.

The language is intentionally carrier-safe: the package **supports underwriting discussions** and a **premium discount support narrative**. It does not promise premium reduction or claim certification.

## Runbook

For the current Phase 1 local report generator, scoring explanation, agent map, LLM behavior, testing commands, and GCP deployment notes, see:

```text
docs/PROJECT_RUNBOOK.md
```

## Architecture

```mermaid
flowchart LR
  UI["React UI"] --> API["FastAPI backend"]
  API --> ORCH["Google ADK-compatible Orchestrator Agent"]
  ORCH --> INTAKE["Intake Agent"]
  ORCH --> RAG["Standards Retrieval Agent"]
  ORCH --> SCORE["BIA & Scoring Agent"]
  ORCH --> RISK["Risk Registry Agent"]
  ORCH --> UW["Underwriting Agent"]
  ORCH --> REPORT["Evidence Report Agent"]
  ORCH --> VALIDATE["Validation Agent"]
  RAG --> DOCS["ISO/DRI DOCX chunks"]
  SCORE --> XLSX["BCP Options XLSX"]
  REPORT --> ART["HTML / DOCX / PDF"]
  API --> DB["SQLite + local files"]
```

```mermaid
sequenceDiagram
  participant User
  participant UI
  participant API
  participant Orchestrator
  participant Agents
  User->>UI: Upload evidence files
  UI->>API: POST /api/assess
  API->>Orchestrator: Run assessment
  Orchestrator->>Agents: Intake, retrieve standards, score, registry, report, validate
  Agents-->>Orchestrator: Structured result
  Orchestrator-->>API: Artifacts and dashboard data
  API-->>UI: Assessment ID
```

```mermaid
flowchart TD
  DOCX["ISO/DRI DOCX"] --> CHUNK["Chunk by heading/section"]
  CHUNK --> EMBED["Local deterministic embeddings"]
  EMBED --> VECTOR["Local JSON vector index or optional Chroma"]
  VECTOR --> RETRIEVE["Clause/practice retrieval"]
  INTAKE["Company entities"] --> GRAPH["GraphRAG-lite NetworkX graph"]
  RETRIEVE --> GRAPH
  GRAPH --> EVIDENCE["Standards alignment and evidence grounding"]
```

```mermaid
flowchart TD
  JSON["Essentials JSON"] --> NORMALIZE["Normalize profile, processes, apps, equipment, suppliers"]
  XLSX["BCP Options XLSX"] --> IMPACT["Impact and recovery strategy extraction"]
  NORMALIZE --> RULES["Deterministic scoring rules"]
  IMPACT --> RULES
  RULES --> PILLARS["Business / Facility / Employee / Cyber scores"]
  PILLARS --> REGISTRY["Residual risk registry"]
  REGISTRY --> DASH["Dashboard and report"]
```

```mermaid
flowchart LR
  DEV["Local repo"] --> BUILD["Cloud Build"]
  BUILD --> AR["Artifact Registry"]
  AR --> RUN["Cloud Run service"]
  RUN --> GCS["Future: GCS uploads/reports"]
  RUN --> VERTEX["Future: Vertex AI Gemini + embeddings"]
  RUN --> SQL["Future: Firestore/Cloud SQL metadata"]
```

## Project Structure

```text
insuracast-bcp/
  backend/app/        FastAPI app, agents, services, scoring, reports
  backend/app/agents/agent.py
                      Google ADK-compatible root_agent and assessment tool
  backend/tests/      Unit and end-to-end orchestration tests
  frontend/src/       React intake, dashboard, and report UI
  data/               Provided standards, template, and sample input files
  storage/            Local runtime output, SQLite DB, generated reports
```

## Local Setup

Prerequisites:

- Python 3.10+
- Node.js 20+ for the React UI
- Optional: Google Cloud SDK for Cloud Run deployment

```bash
cd insuracast-bcp
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
```

Run the backend:

```bash
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8080
```

Run the frontend:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. If you click **Generate Assessment** without uploading files, the bundled sample files in `data/` are used.

## Sample Input

The bundled sample Essentials JSON describes `Lakeside Family Care & Diagnostics (Demo)`, a 42-employee outpatient clinic in Austin, TX. The Excel workbook is parsed for BCP option impacts, RTOs, and recovery strategy text. The report template contains yellow-highlighted sample placeholders; DOCX generation replaces those highlighted placeholders with grounded company-specific content and adds a generated appendix.

Run a local sample through the backend orchestration path:

```bash
pytest backend/tests/test_agents.py
```

Generated artifacts are written under `storage/tenants/{company_id}/assessments/{assessment_id}/reports/`.

## API

- `POST /api/upload`
- `POST /api/assess`
- `GET /api/assessment/{assessment_id}`
- `GET /api/assessment/{assessment_id}/dashboard`
- `GET /api/assessment/{assessment_id}/risk-registry`
- `GET /api/assessment/{assessment_id}/report/html`
- `GET /api/assessment/{assessment_id}/report/docx`
- `GET /api/assessment/{assessment_id}/report/pdf`
- `POST /api/ingest/standards`

Upload-first flow:

```bash
curl -F "company_id=demo" -F "essentials_json=@data/samples/json.txt" http://localhost:8080/api/upload
curl -F "assessment_id=ASSESSMENT_ID_FROM_UPLOAD" http://localhost:8080/api/assess
```

## Scoring Model

All numeric scores come from deterministic Python rules in `backend/app/services/scoring_service.py` and helpers in `backend/app/scoring/score_model.py`.

- Pillar scores are 0-100.
- 90-100: Strong / carrier-ready.
- 75-89: Good / discount-supporting with minor gaps.
- 60-74: Moderate / improvement required.
- 40-59: Weak / material gaps.
- 0-39: High risk / not carrier-ready.

Residual risk uses:

```text
residual_risk = likelihood * impact * control_adjustment * 4
```

The LLM abstraction is used only for narrative-style generation and can run in `mock` mode. It is not the source of truth for scoring.

## Google ADK

The ADK-compatible entrypoint is `backend/app/agents/agent.py`. It defines a `root_agent` and a `run_insuracast_assessment` tool wrapper around the deterministic orchestrator. If `google-adk` is installed, ADK can load the root agent; otherwise the backend uses the local orchestrator directly.

Example ADK dev run from the project root:

```bash
adk run backend/app/agents
```

The FastAPI application remains the production API surface; ADK is used as the agent framework layer for tool-style orchestration and future agent evaluation.

## RAG and GraphRAG

The MVP parses ISO/DRI DOCX files, chunks by headings/sections, and stores a local JSON vector index by default. Set `VECTOR_STORE=chroma` and install `chromadb` if you want to exercise the optional Chroma path locally. GraphRAG-lite writes a NetworkX node-link graph with company processes, applications, equipment, suppliers, risks, controls, standards clauses, scores, RTO/RPO, and insurance lines.

## Tests

```bash
pytest backend/tests
```

Frontend build:

```bash
cd frontend
npm install
npm run build
```

## Google Cloud Run Deployment

1. Authenticate:

```bash
gcloud auth login
gcloud config set project PROJECT_ID
```

2. Enable services and deploy:

```bash
cd insuracast-bcp
PROJECT_ID=your-project REGION=us-central1 ./deploy-cloudrun.sh
```

3. Optional environment variables:

```bash
gcloud run services update insuracast-bcp \
  --region us-central1 \
  --set-env-vars LLM_PROVIDER=vertex,VERTEX_MODEL=gemini-1.5-pro,GCP_PROJECT_ID=PROJECT_ID,GCP_LOCATION=us-central1
```

4. Test:

```bash
curl https://YOUR-CLOUD-RUN-URL/healthz
```

## References

- Google ADK Python quickstart: https://google.github.io/adk-docs/get-started/python/
- Google ADK agents overview: https://google.github.io/adk-docs/agents/
- Google ADK models and authentication: https://google.github.io/adk-docs/agents/models/

## Production Notes

- Local filesystem storage is isolated by `company_id` and `assessment_id`.
- SQLite is used for MVP metadata.
- `StorageService`, `LocalRepository`, and `GCSRepository` are separated so uploads and reports can move to GCS.
- RAG and GraphRAG-lite interfaces can be replaced with Vertex AI Vector Search, BigQuery vector search, AlloyDB, Neo4j, or an enterprise graph/vector store.
- Add authentication/SSO at the FastAPI middleware layer where `AUTH_ENABLED` is defined.
- Logs should avoid PII; production logging should mask emails and phone numbers before emission.
