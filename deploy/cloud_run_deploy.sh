#!/usr/bin/env bash

# Exit immediately if a command exits with a non-zero status
set -eo pipefail

# ==============================================================================
# AgroSentinel - Google Cloud Run Deployment Script Template
# ==============================================================================
# This script serves as a deployment recipe for shipping the AgroSentinel container
# to Google Cloud Run. Follow these steps to configure and run it:
#
# Prerequisite:
# 1. Install Google Cloud SDK (gcloud CLI)
# 2. Authenticate: `gcloud auth login`
# 3. Configure project: `gcloud config set project <PROJECT_ID>`
# ==============================================================================

# 1. Variables Definition
PROJECT_ID=$(gcloud config get-value project)
SERVICE_NAME="agrosentinel-service"
REGION="us-central1"
IMAGE_NAME="gcr.io/${PROJECT_ID}/${SERVICE_NAME}:latest"

echo "=== Deploying AgroSentinel to Cloud Run ==="
echo "Project ID:   ${PROJECT_ID}"
echo "Service Name: ${SERVICE_NAME}"
echo "Region:       ${REGION}"
echo "Docker Image: ${IMAGE_NAME}"
echo "==========================================="

# 2. Build Container Image using Cloud Build (remote serverless build)
# This builds the image based on Dockerfile and pushes it to Google Container Registry/Artifact Registry.
echo "Building docker image via Cloud Build..."
# gcloud builds submit --tag "${IMAGE_NAME}" .

# 3. Deploy to Google Cloud Run
# Notice: For security compliance in production, we should map GEMINI_API_KEY from Google Secret Manager.
# Example Secret setup:
#   gcloud secrets create GEMINI_API_KEY --data-file=- <<< "your_api_key"
#   gcloud secrets add-iam-policy-binding GEMINI_API_KEY --member="serviceAccount:<project-number>-compute@developer.gserviceaccount.com" --role="roles/secretmanager.secretAccessor"
#
echo "Deploying container image to Cloud Run..."
# gcloud run deploy "${SERVICE_NAME}" \
#   --image "${IMAGE_NAME}" \
#   --region "${REGION}" \
#   --platform managed \
#   --allow-unauthenticated \
#   --set-secrets="GEMINI_API_KEY=GEMINI_API_KEY:latest" \
#   --set-env-vars="PORT=8080,HOST=0.0.0.0,INSURANCE_CONFIDENCE_THRESHOLD=0.80,INSURANCE_RISK_THRESHOLD=0.70"

echo "=== Deployment Finished (SKELETON ONLY) ==="
