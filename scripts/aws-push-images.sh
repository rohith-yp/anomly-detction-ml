#!/usr/bin/env bash
set -euo pipefail

# Build VIGIL backend + frontend images and push them to AWS ECR.
#
# Required env:
#   AWS_ACCOUNT_ID   e.g. 123456789012
#   AWS_REGION       e.g. us-east-1
# Optional env:
#   IMAGE_TAG        defaults to git commit short sha (or 'latest' if not a git repo)
#   BACKEND_REPO     defaults to 'vigil-backend'
#   FRONTEND_REPO    defaults to 'vigil-frontend'

: "${AWS_ACCOUNT_ID:?AWS_ACCOUNT_ID is required}"
: "${AWS_REGION:?AWS_REGION is required}"

IMAGE_TAG="${IMAGE_TAG:-$(git rev-parse --short HEAD 2>/dev/null || echo latest)}"
BACKEND_REPO="${BACKEND_REPO:-vigil-backend}"
FRONTEND_REPO="${FRONTEND_REPO:-vigil-frontend}"

REGISTRY="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"

echo "==> Logging in to ECR ($REGISTRY)"
aws ecr get-login-password --region "$AWS_REGION" \
  | docker login --username AWS --password-stdin "$REGISTRY"

echo "==> Building backend image (tag: $IMAGE_TAG)"
DOCKER_BUILDKIT=1 docker build \
  -f backend/Dockerfile \
  -t "${BACKEND_REPO}:${IMAGE_TAG}" \
  -t "${BACKEND_REPO}:latest" \
  .

echo "==> Building frontend image (tag: $IMAGE_TAG)"
DOCKER_BUILDKIT=1 docker build \
  -f frontend/Dockerfile \
  -t "${FRONTEND_REPO}:${IMAGE_TAG}" \
  -t "${FRONTEND_REPO}:latest" \
  .

echo "==> Tagging + pushing backend"
docker tag "${BACKEND_REPO}:${IMAGE_TAG}" "${REGISTRY}/${BACKEND_REPO}:${IMAGE_TAG}"
docker tag "${BACKEND_REPO}:latest"       "${REGISTRY}/${BACKEND_REPO}:latest"
docker push "${REGISTRY}/${BACKEND_REPO}:${IMAGE_TAG}"
docker push "${REGISTRY}/${BACKEND_REPO}:latest"

echo "==> Tagging + pushing frontend"
docker tag "${FRONTEND_REPO}:${IMAGE_TAG}" "${REGISTRY}/${FRONTEND_REPO}:${IMAGE_TAG}"
docker tag "${FRONTEND_REPO}:latest"       "${REGISTRY}/${FRONTEND_REPO}:latest"
docker push "${REGISTRY}/${FRONTEND_REPO}:${IMAGE_TAG}"
docker push "${REGISTRY}/${FRONTEND_REPO}:latest"

cat <<EOF

Done.

Images pushed:
  ${REGISTRY}/${BACKEND_REPO}:${IMAGE_TAG}
  ${REGISTRY}/${BACKEND_REPO}:latest
  ${REGISTRY}/${FRONTEND_REPO}:${IMAGE_TAG}
  ${REGISTRY}/${FRONTEND_REPO}:latest

Next:
  - Update aws/ecs-task-definition.example.json with your real account/repo URIs
    and register it via:
      aws ecs register-task-definition --cli-input-json file://aws/ecs-task-definition.example.json
  - Force a new deployment:
      aws ecs update-service --cluster vigil --service vigil --force-new-deployment
EOF
