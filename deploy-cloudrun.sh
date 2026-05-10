#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-}"
REGION="${REGION:-us-central1}"
REPOSITORY="${REPOSITORY:-insuracast}"
SERVICE="${SERVICE:-insuracast-bcp}"
LLM_PROVIDER="${LLM_PROVIDER:-mock}"

if [[ -z "$PROJECT_ID" ]]; then
  echo "Set PROJECT_ID before running: PROJECT_ID=your-project ./deploy-cloudrun.sh"
  exit 1
fi

gcloud config set project "$PROJECT_ID"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com aiplatform.googleapis.com storage.googleapis.com secretmanager.googleapis.com
gcloud artifacts repositories create "$REPOSITORY" --repository-format=docker --location="$REGION" --description="InsuraCast containers" || true
gcloud builds submit --config cloudbuild.yaml --substitutions _REGION="$REGION",_REPOSITORY="$REPOSITORY",_LLM_PROVIDER="$LLM_PROVIDER" .
gcloud run services describe "$SERVICE" --region "$REGION" --format='value(status.url)'
