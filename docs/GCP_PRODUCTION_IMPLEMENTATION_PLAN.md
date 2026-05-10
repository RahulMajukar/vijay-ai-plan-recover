# InsuraCast GCP Production Implementation Plan

This plan explains the recommended end-to-end path to move InsuraCast / Plan & Recover BCP from the current local Phase 1 report generator into a production-grade Google Cloud Platform deployment.

The most important production principle is: keep the deterministic report engine, but replace local runtime assumptions with cloud storage, metadata, authentication, async execution, observability, and least-privilege access.

## 1. Production Goal

Production should allow an authenticated user to upload or select a client Essentials JSON, ISO/DRI standards files, Excel scoring workbook, and report template, then generate a carrier-facing InsuraCast evidence package with durable cloud outputs.

Primary production outputs:

```text
insuracast_evidence_package.docx
insuracast_evidence_package.html
scoring_dashboard.html
scoring_summary.json
risk_registry.json
yellow_highlight_inventory.json
```

Production language must remain carrier-safe:

- Use "supports underwriting discussions".
- Use "evidence package".
- Use "risk posture".
- Use "premium discount support narrative".
- Do not promise a discount.
- Do not claim ISO certification or official certification unless supplied evidence proves it.
- Numeric scores must remain deterministic Python calculations, not LLM output.

## 2. Target GCP Architecture

```mermaid
flowchart TD
  USER["Authenticated user"] --> WEB["Frontend web app"]
  WEB --> API["Cloud Run: insuracast-api"]

  API --> AUTH["Identity Platform or IAP"]
  API --> DB["Firestore Native: tenants, clients, assessments, artifacts"]
  API --> GCS_IN["Cloud Storage: client inputs"]
  API --> TASKS["Cloud Tasks queue"]

  TASKS --> WORKER["Private Cloud Run: insuracast-worker"]
  WORKER --> GCS_IN
  WORKER --> GCS_STD["Cloud Storage: standards and templates"]
  WORKER --> GCS_OUT["Cloud Storage: generated reports"]
  WORKER --> DB
  WORKER --> VERTEX["Optional Vertex AI Gemini"]
  WORKER --> SECRETS["Secret Manager"]

  API --> GCS_OUT
  WEB --> API

  BUILD["Cloud Build"] --> AR["Artifact Registry"]
  AR --> API
  AR --> WORKER

  API --> LOGS["Cloud Logging / Monitoring / Error Reporting"]
  WORKER --> LOGS
```

Recommended GCP services:

| Need | Recommended Service |
| --- | --- |
| HTTP API | Cloud Run service |
| Report-generation worker | Private Cloud Run service behind Cloud Tasks, or Cloud Run Job for batch mode |
| Container registry | Artifact Registry |
| CI/CD | Cloud Build trigger |
| Client input files | Cloud Storage |
| Generated report artifacts | Cloud Storage |
| Metadata and job status | Firestore in Native mode |
| Secrets and API keys | Secret Manager |
| Optional LLM | Vertex AI Gemini |
| Async orchestration | Cloud Tasks |
| Event-driven input trigger option | Eventarc from Cloud Storage |
| Auth | Identity Platform for external users, IAP for internal/admin use |
| Logs and metrics | Cloud Logging, Cloud Monitoring, Error Reporting |

## 3. Why The Current Local Design Must Change

The current Phase 1 command is correct for local evidence package generation:

```powershell
python -m backend.run_generate_report --client-json data/clients/client_001/essentials.json --output-dir output/client_001
```

For production, three assumptions must change:

1. Local filesystem output is not durable in Cloud Run.
2. Long report generation should not block a user-facing request.
3. Real client data must not be exposed through unauthenticated public endpoints.

Cloud Run can write to the container filesystem, but Google documents that it is in-memory and does not persist when the instance stops. Therefore generated reports must be written to Cloud Storage, not only local `output/`.

Cloud Run service request timeout defaults to 5 minutes and can be increased up to 60 minutes, but report generation should still be run asynchronously so browser requests do not wait on DOCX generation.

## 4. Recommended Production Data Flow

```mermaid
sequenceDiagram
  participant User
  participant Web
  participant API as Cloud Run API
  participant DB as Firestore
  participant GCS as Cloud Storage
  participant Tasks as Cloud Tasks
  participant Worker as Cloud Run Worker

  User->>Web: Sign in
  Web->>API: Create assessment
  API->>DB: Create assessment metadata
  API->>GCS: Generate upload URLs or accept upload
  User->>GCS: Upload Essentials JSON / supporting files
  Web->>API: Start report generation
  API->>Tasks: Enqueue generate-report task
  API->>Web: Return assessment_id and status=queued
  Tasks->>Worker: Invoke private task endpoint
  Worker->>GCS: Read client inputs, standards, Excel, template
  Worker->>Worker: Run deterministic scoring and report rendering
  Worker->>GCS: Write DOCX, HTML, dashboard, JSON outputs
  Worker->>DB: Mark assessment complete with artifact URIs
  Web->>API: Poll status
  API->>DB: Read status and artifact metadata
  API->>Web: Return signed download URLs or stream files
```

## 5. Production GCP Resource Model

Use separate projects for environments:

```text
insuracast-dev
insuracast-staging
insuracast-prod
```

Minimum production resources:

```text
Cloud Run services:
  insuracast-api
  insuracast-worker

Artifact Registry:
  us-central1-docker.pkg.dev/PROJECT_ID/insuracast/insuracast-api
  us-central1-docker.pkg.dev/PROJECT_ID/insuracast/insuracast-worker

Cloud Storage buckets:
  PROJECT_ID-insuracast-inputs
  PROJECT_ID-insuracast-artifacts
  PROJECT_ID-insuracast-standards

Firestore:
  Native mode database

Cloud Tasks:
  report-generation-queue

Secret Manager:
  gemini-api-key, if Gemini API key path is used
  other third-party credentials, if any

Service accounts:
  insuracast-api-sa
  insuracast-worker-sa
  insuracast-build-sa
```

## 6. Firestore Data Model

Use Firestore Native mode for new application metadata.

Suggested collections:

```text
tenants/{tenant_id}
tenants/{tenant_id}/clients/{client_id}
tenants/{tenant_id}/assessments/{assessment_id}
tenants/{tenant_id}/assessments/{assessment_id}/artifacts/{artifact_id}
tenants/{tenant_id}/assessments/{assessment_id}/events/{event_id}
```

Assessment document:

```json
{
  "tenant_id": "tenant_001",
  "client_id": "client_002",
  "assessment_id": "assessment_20260509_001",
  "company_name": "Client Company Name",
  "status": "queued|running|complete|failed",
  "input_prefix": "gs://PROJECT_ID-insuracast-inputs/tenant_001/client_002/assessment_001/",
  "artifact_prefix": "gs://PROJECT_ID-insuracast-artifacts/tenant_001/client_002/assessment_001/",
  "overall_readiness_score": 82.5,
  "business_score": 80,
  "facility_score": 84,
  "employee_score": 78,
  "cyber_score": 88,
  "created_at": "...",
  "updated_at": "...",
  "completed_at": null,
  "error_message": null
}
```

Artifact document:

```json
{
  "artifact_type": "docx|html|dashboard|json",
  "file_name": "insuracast_evidence_package.docx",
  "gcs_uri": "gs://PROJECT_ID-insuracast-artifacts/...",
  "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "created_at": "..."
}
```

## 7. Required Code Refactor

The production-ready code should not call the CLI directly from API endpoints. Extract the current local pipeline into a reusable service.

### 7.1 Extract Report Pipeline

Create:

```text
backend/services/report_generation_pipeline.py
```

Responsibility:

- Accept paths or storage object references.
- Load Essentials JSON.
- Load ISO/DRI DOCX.
- Load Excel workbook.
- Load report template.
- Scan yellow highlights.
- Run deterministic scoring.
- Run report agent.
- Render DOCX, HTML, dashboard, JSON.
- Return structured artifact metadata.

`backend/run_generate_report.py` should become a thin CLI wrapper around this pipeline.

### 7.2 Add Storage Adapter

Create:

```text
backend/services/storage_adapter.py
```

Implement:

```text
LocalStorageAdapter
GCSStorageAdapter
```

The local adapter reads/writes project files as it does today. The GCS adapter downloads cloud inputs to `/tmp/{assessment_id}/inputs`, writes outputs to `/tmp/{assessment_id}/outputs`, then uploads final artifacts to Cloud Storage.

### 7.3 Add Metadata Repository

Create:

```text
backend/services/metadata_repository.py
```

Implement:

```text
LocalMetadataRepository
FirestoreMetadataRepository
```

Responsibilities:

- Create assessment.
- Update status.
- Store scores.
- Store artifact metadata.
- Store error details.
- Store audit events.

### 7.4 Add Worker Endpoint

Add a private worker endpoint:

```text
POST /internal/tasks/generate-report
```

Request body:

```json
{
  "tenant_id": "tenant_001",
  "client_id": "client_002",
  "assessment_id": "assessment_001",
  "input_prefix": "gs://PROJECT_ID-insuracast-inputs/tenant_001/client_002/assessment_001/",
  "artifact_prefix": "gs://PROJECT_ID-insuracast-artifacts/tenant_001/client_002/assessment_001/"
}
```

This endpoint should:

1. Validate the Cloud Tasks OIDC identity.
2. Mark assessment `running`.
3. Download required inputs.
4. Run the report pipeline.
5. Upload outputs.
6. Mark assessment `complete`.
7. On error, mark assessment `failed` and store sanitized error details.

### 7.5 Add API Endpoints

Production API endpoints:

```text
POST /api/clients
POST /api/assessments
POST /api/assessments/{assessment_id}/uploads
POST /api/assessments/{assessment_id}/generate
GET  /api/assessments/{assessment_id}
GET  /api/assessments/{assessment_id}/artifacts
GET  /api/assessments/{assessment_id}/artifacts/{artifact_id}/download
```

The download endpoint should either:

- Stream from Cloud Storage through the API, or
- Return a short-lived signed URL.

Signed URLs are convenient, but they grant temporary access to whoever possesses the URL, so keep expiration short and audit their creation.

## 8. Authentication And Authorization

Recommended options:

### Option A: External SMB Customer Portal

Use Identity Platform.

Flow:

1. User signs in through the frontend.
2. Frontend obtains an ID token.
3. Frontend sends `Authorization: Bearer <ID_TOKEN>` to the API.
4. API verifies ID token and maps user to tenant/client permissions.

### Option B: Internal/Admin-Only Tool

Use Identity-Aware Proxy in front of Cloud Run.

This is simpler for a controlled internal user group.

### Service-to-Service Auth

Use IAM and service accounts:

```text
insuracast-api-sa -> can enqueue Cloud Tasks, read/write assessment metadata, create signed URLs
insuracast-worker-sa -> can read inputs, read standards/templates, write artifacts, update metadata, call Vertex AI if enabled
cloud-tasks-sa -> can invoke insuracast-worker
```

Do not deploy real client-data endpoints with `--allow-unauthenticated`.

## 9. IAM Design

Use least privilege.

Suggested service account roles:

```text
insuracast-api-sa:
  roles/datastore.user
  roles/cloudtasks.enqueuer
  roles/storage.objectUser on inputs/artifacts buckets, scoped where possible
  roles/iam.serviceAccountTokenCreator only if generating signed URLs through service account signing

insuracast-worker-sa:
  roles/datastore.user
  roles/storage.objectViewer on input and standards/template buckets
  roles/storage.objectCreator or storage.objectUser on artifacts bucket
  roles/aiplatform.user only if Vertex AI is enabled
  roles/secretmanager.secretAccessor only for required secrets

cloud-tasks-sa:
  roles/run.invoker on insuracast-worker only

insuracast-build-sa:
  roles/cloudbuild.builds.builder
  roles/artifactregistry.writer
  roles/run.admin
  roles/iam.serviceAccountUser for deploy service accounts
```

## 10. LLM Production Policy

Production should keep this rule:

```text
LLM may explain and draft narrative.
LLM must not calculate numeric scores.
```

Recommended settings:

```text
USE_MOCK_LLM=true for deterministic staging/UAT
LLM_PROVIDER=vertex for production narrative enhancement only after validation
temperature=0 or lowest practical setting
```

Store enough traceability for each LLM narrative:

- model name
- prompt template version
- source evidence hash
- deterministic scoring JSON hash
- generated narrative
- guardrail validation result

If the narrative contains forbidden terms such as "guaranteed discount", "ISO certified", or "official certification", reject and fall back to deterministic mock narrative.

## 11. CI/CD Plan

Use:

- GitHub or another Git provider.
- Cloud Build trigger.
- Artifact Registry.
- Cloud Run deploy.

Pipeline:

```text
Pull request:
  run unit tests
  run report-generation smoke test with USE_MOCK_LLM=true
  run lint/type checks if added

Merge to main:
  build container
  push to Artifact Registry
  deploy to staging Cloud Run
  run smoke tests against staging /healthz and sample assessment

Release tag:
  deploy same image digest to production
```

Keep staging and production deployments separate. Do not build a different image for production after staging validation; promote the tested image digest.

## 12. Deployment Commands

Set variables:

```bash
PROJECT_ID=your-prod-project
REGION=us-central1
REPOSITORY=insuracast
API_SERVICE=insuracast-api
WORKER_SERVICE=insuracast-worker
```

Enable APIs:

```bash
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  storage.googleapis.com \
  firestore.googleapis.com \
  cloudtasks.googleapis.com \
  secretmanager.googleapis.com \
  aiplatform.googleapis.com \
  eventarc.googleapis.com \
  logging.googleapis.com \
  monitoring.googleapis.com
```

Create Artifact Registry:

```bash
gcloud artifacts repositories create $REPOSITORY \
  --repository-format=docker \
  --location=$REGION \
  --description="InsuraCast production containers"
```

Create buckets:

```bash
gcloud storage buckets create gs://$PROJECT_ID-insuracast-inputs --location=$REGION
gcloud storage buckets create gs://$PROJECT_ID-insuracast-artifacts --location=$REGION
gcloud storage buckets create gs://$PROJECT_ID-insuracast-standards --location=$REGION
```

Create Cloud Tasks queue:

```bash
gcloud tasks queues create report-generation-queue --location=$REGION
```

Build and push image:

```bash
gcloud builds submit \
  --tag $REGION-docker.pkg.dev/$PROJECT_ID/$REPOSITORY/insuracast-bcp:latest
```

Deploy API:

```bash
gcloud run deploy $API_SERVICE \
  --image $REGION-docker.pkg.dev/$PROJECT_ID/$REPOSITORY/insuracast-bcp:latest \
  --region $REGION \
  --service-account insuracast-api-sa@$PROJECT_ID.iam.gserviceaccount.com \
  --no-allow-unauthenticated \
  --set-env-vars APP_ENV=prod,STORAGE_BACKEND=gcs,METADATA_BACKEND=firestore,LLM_PROVIDER=mock,USE_MOCK_LLM=true
```

Deploy worker:

```bash
gcloud run deploy $WORKER_SERVICE \
  --image $REGION-docker.pkg.dev/$PROJECT_ID/$REPOSITORY/insuracast-bcp:latest \
  --region $REGION \
  --service-account insuracast-worker-sa@$PROJECT_ID.iam.gserviceaccount.com \
  --no-allow-unauthenticated \
  --set-env-vars APP_ENV=prod,STORAGE_BACKEND=gcs,METADATA_BACKEND=firestore,LLM_PROVIDER=mock,USE_MOCK_LLM=true \
  --timeout=3600 \
  --memory=2Gi \
  --cpu=2
```

Grant Cloud Tasks permission to invoke the worker:

```bash
gcloud run services add-iam-policy-binding $WORKER_SERVICE \
  --region=$REGION \
  --member="serviceAccount:cloud-tasks-sa@$PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/run.invoker"
```

## 13. Observability And Operations

Add structured logging with fields:

```text
tenant_id
client_id
assessment_id
stage
status
duration_ms
artifact_count
error_code
```

Create alerts for:

- Worker task failures.
- Assessment stuck in `running`.
- Cloud Run 5xx rate.
- Cloud Tasks retry/dead-letter growth.
- High memory usage.
- Vertex AI failures if real LLM enabled.

Add a cleanup job:

- Delete `/tmp` files after each worker run.
- Apply lifecycle policy to old generated artifacts if business rules allow.
- Retain audit events and final reports according to customer/insurance retention requirements.

## 14. Security And Compliance Checklist

Before production go-live:

- Authentication enabled.
- Tenant isolation enforced in every query and storage prefix.
- No public unauthenticated report endpoints.
- Least-privilege service accounts.
- Secrets stored in Secret Manager.
- No service account key files in repo or container image.
- Logs redact emails, phone numbers, and sensitive client notes where possible.
- Generated signed URLs expire quickly.
- Upload file type and size validation.
- Malware scanning process for uploaded DOCX/XLSX if required.
- Audit trail for upload, generation, download, and deletion events.
- Backup and retention policy defined.
- Data deletion process defined for client offboarding.
- Production terms reviewed for not promising premium discounts or certification.

## 15. Implementation Phases

### Phase 0: Production Readiness Baseline

Deliverables:

- Confirm local Phase 1 generator passes all tests.
- Confirm multi-client generation works.
- Confirm DOCX output has no yellow highlights.
- Freeze scoring logic version.
- Add `scoring_model_version` to `scoring_summary.json`.

### Phase 1: Cloud Foundation

Deliverables:

- Create dev/staging/prod GCP projects.
- Enable required APIs.
- Create Artifact Registry.
- Create Cloud Storage buckets.
- Create Firestore database.
- Create service accounts and IAM bindings.
- Create Cloud Tasks queue.
- Store secrets in Secret Manager.

### Phase 2: Storage And Metadata Refactor

Deliverables:

- `StorageAdapter` with local and GCS implementations.
- `MetadataRepository` with local and Firestore implementations.
- Reusable `ReportGenerationPipeline`.
- CLI still works locally.
- Unit tests for local and mocked GCS/Firestore paths.

### Phase 3: Production API

Deliverables:

- Auth middleware.
- Tenant/client/assessment model.
- Upload endpoints.
- Generate endpoint that enqueues Cloud Tasks.
- Status endpoint.
- Artifact download endpoint.
- Tenant-level access checks.

### Phase 4: Worker Service

Deliverables:

- Private Cloud Run worker endpoint.
- Cloud Tasks OIDC validation.
- GCS input download.
- Report generation pipeline execution.
- GCS artifact upload.
- Firestore status updates.
- Retry-safe idempotency using assessment status and artifact existence.

### Phase 5: CI/CD

Deliverables:

- Cloud Build trigger for PR checks.
- Cloud Build trigger for staging deployment.
- Production release process using approved image digest.
- Smoke tests after deployment.

### Phase 6: Real LLM Option

Deliverables:

- Vertex AI provider implementation behind `LLMService`.
- Prompt/version traceability.
- Guardrail validator.
- Deterministic fallback narrative.
- UAT approval before enabling in production.

### Phase 7: Observability And Security Hardening

Deliverables:

- Structured logs.
- Cloud Monitoring dashboards.
- Error Reporting enabled.
- Alerts for failed jobs and 5xx rates.
- Audit event collection.
- Signed URL policy.
- Log redaction.

### Phase 8: UAT

Deliverables:

- Generate reports for `client_001`, `client_002`, and `client_003`.
- Validate selected client name appears.
- Validate old sample text is absent.
- Validate no yellow highlights remain.
- Validate deterministic repeated runs.
- Validate dashboard and JSON outputs.
- Validate carrier-facing language.
- Validate no prohibited claims.

### Phase 9: Go-Live

Deliverables:

- Deploy production.
- Disable unauthenticated access.
- Run production smoke test.
- Generate first controlled production client report.
- Review generated artifacts manually.
- Document rollback process.
- Start operational monitoring.

## 16. Suggested First Engineering Tickets

1. Extract `ReportGenerationPipeline` from `backend/run_generate_report.py`.
2. Add `StorageAdapter` interface plus `LocalStorageAdapter`.
3. Add `GCSStorageAdapter`.
4. Add `MetadataRepository` interface plus `FirestoreMetadataRepository`.
5. Add production assessment API endpoints.
6. Add Cloud Tasks enqueue logic.
7. Add private worker endpoint.
8. Add Cloud Run service account and IAM setup script.
9. Add staging Cloud Build pipeline.
10. Add production smoke test that runs one mock report generation.

## 17. Key Risks

| Risk | Mitigation |
| --- | --- |
| Local filesystem assumptions break in Cloud Run | Use `/tmp` only for temporary work; write all final outputs to GCS |
| Long report generation times out | Use Cloud Tasks plus private worker, or Cloud Run Jobs for batch |
| Unauthorized access to client reports | Identity Platform/IAP, tenant checks, private worker, signed URL expiry |
| LLM invents facts | Keep deterministic narrative by default; validate and reject prohibited language |
| Scores change unexpectedly | Version scoring logic and test repeated deterministic runs |
| Uploaded documents contain sensitive data | Restrict bucket access, avoid logging file contents, define retention/deletion |
| Word rendering fails in cloud | Keep python-docx path deterministic; add smoke test that opens/parses generated DOCX |

## 18. Official Google Cloud References

- Cloud Run container runtime contract and filesystem behavior: https://cloud.google.com/run/docs/container-contract
- Cloud Run request timeout: https://cloud.google.com/run/docs/configuring/request-timeout
- Cloud Run jobs: https://cloud.google.com/run/docs/execute/jobs
- Cloud Run user authentication: https://cloud.google.com/run/docs/authenticating/end-users
- Cloud Run service-to-service authentication: https://cloud.google.com/run/docs/authenticating/service-to-service
- Cloud Run IAM access control: https://cloud.google.com/run/docs/securing/managing-access
- Cloud Run continuous deployment with Cloud Build: https://cloud.google.com/run/docs/continuous-deployment-with-cloud-build
- Artifact Registry overview: https://cloud.google.com/artifact-registry/docs
- Cloud Tasks with Cloud Run: https://cloud.google.com/run/docs/triggering/using-tasks
- Eventarc Cloud Storage triggers for Cloud Run: https://cloud.google.com/run/docs/triggering/storage-triggers
- Cloud Storage signed URLs: https://cloud.google.com/storage/docs/access-control/signed-urls
- Firestore Native mode overview: https://docs.cloud.google.com/firestore/native/docs/overview
- Secret Manager overview: https://cloud.google.com/secret-manager/docs
- Vertex AI Gemini quickstart: https://cloud.google.com/vertex-ai/generative-ai/docs/start/quickstart
