#!/usr/bin/env bash
# Build the agent image (linux/arm64), push it to ECR tagged with the git SHA, and roll the service
# through Terraform so the task definition in state always matches what runs.
set -euo pipefail
export AWS_PAGER=""
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
cd "$ROOT/infra"
REPO=$(terraform output -raw ecr_repository)
TAG=$(git -C "$ROOT" rev-parse --short HEAD)$(git -C "$ROOT" diff --quiet HEAD -- agent config || echo "-dirty")

export AWS_REGION=$(cut -d. -f4 <<<"$REPO") # <acct>.dkr.ecr.<region>...; the CLI default may differ
aws ecr get-login-password | docker login --username AWS --password-stdin "${REPO%%/*}"
docker buildx build --platform linux/arm64 --build-context config="$ROOT/config" \
  -t "$REPO:$TAG" --push "$ROOT/agent"

terraform apply -auto-approve -var "image_tag=$TAG" "$@"
# the service ignores task_definition changes (CD owns them, ADR-0010), so roll it explicitly
aws ecs update-service --cluster "$(terraform output -raw cluster)" --service "$(terraform output -raw service)" \
  --task-definition "$(terraform output -raw task_definition_arn)" >/dev/null
aws ecs wait services-stable --cluster "$(terraform output -raw cluster)" --services "$(terraform output -raw service)"
URL=$(terraform output -raw api_url)
echo "deployed $TAG -> $URL"
curl -fsS "$URL/health" && echo
