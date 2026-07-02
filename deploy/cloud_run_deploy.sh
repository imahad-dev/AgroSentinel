#!/usr/bin/env bash

# Exit immediately if a command exits with a non-zero status
set -eo pipefail

# ==============================================================================
# AgroSentinel - Google Cloud Run Deployment Script
# ==============================================================================
# Prerequisites:
# 1. Install Google Cloud SDK (gcloud CLI)
# 2. Authenticate: `gcloud auth login`
# 3. Configure project: `gcloud config set project <PROJECT_ID>`
# 4. Enable APIs:
#      gcloud services enable run.googleapis.com
#      gcloud services enable cloudbuild.googleapis.com
#      gcloud services enable artifactregistry.googleapis.com
# ==============================================================================

# 1. Variables Definition
PROJECT_ID=$(gcloud config get-value project 2>/dev/null)
if [ -z "$PROJECT_ID" ] || [ "$PROJECT_ID" = "(unset)" ] || [ "$PROJECT_ID" = "unset" ]; then
    echo "ERROR: No GCP project configured. Run: gcloud config set project <PROJECT_ID>"
    exit 1
fi

SERVICE_NAME="agrosentinel"
REGION="${CLOUD_RUN_REGION:-us-central1}"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "=== Deploying AgroSentinel to Cloud Run ==="
echo "Project ID:   ${PROJECT_ID}"
echo "Service Name: ${SERVICE_NAME}"
echo "Region:       ${REGION}"
echo "Docker Image: ${IMAGE_NAME}"
echo "==========================================="

# Note: For production security, GEMINI_API_KEY must be stored in GCP Secret Manager.
# Before running this script, ensure the secret is created:
#   gcloud secrets create GEMINI_API_KEY --data-file=- <<< "your_api_key"
#   gcloud secrets add-iam-policy-binding GEMINI_API_KEY \
#     --member="serviceAccount:<project-number>-compute@developer.gserviceaccount.com" \
#     --role="roles/secretmanager.secretAccessor"

# 2. Build Container Image using Cloud Build (remote serverless build)
echo "Building docker image via Cloud Build..."
gcloud builds submit --tag "${IMAGE_NAME}" .

# 3. Deploy to Google Cloud Run
# Note: The service is deployed with --allow-unauthenticated to serve the public UI.
# The underlying /api/diagnose endpoints are protected by rate limiting and input 
# sanitization guards in core/security.py.
echo "Deploying container image to Cloud Run..."
gcloud run deploy "${SERVICE_NAME}" \
  --image "${IMAGE_NAME}" \
  --region "${REGION}" \
  --platform managed \
  --allow-unauthenticated \
  --memory 1Gi \
  --cpu 1 \
  --timeout 120 \
  --max-instances 3 \
  --set-secrets="GEMINI_API_KEY=GEMINI_API_KEY:latest" \
  --set-env-vars="RAIN_THRESHOLD_MM=10.0"

# 5. Get the deployed service URL
SERVICE_URL=$(gcloud run services describe "${SERVICE_NAME}" \
  --region "${REGION}" \
  --format='value(status.url)')

echo "==========================================="
echo "Deployment Complete!"
echo "Service URL: ${SERVICE_URL}"
echo "Health check: curl ${SERVICE_URL}/health"
echo "==========================================="
