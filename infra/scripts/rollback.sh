#!/usr/bin/env bash
# Roll the service back to an earlier image tag (spec 003 T-50). Migrations are additive and stay
# applied; old images ignore the new tables. Usage: rollback.sh <image-tag> [terraform args]
# Tags in ECR: aws ecr describe-images --repository-name gtmlab-agent --region sa-east-1
set -euo pipefail
export AWS_PAGER=""
TAG=${1:?usage: rollback.sh <image-tag>}; shift
cd "$(dirname "$0")/.."
export AWS_REGION=$(terraform output -raw region)
aws ecr describe-images --repository-name gtmlab-agent --image-ids imageTag="$TAG" >/dev/null \
  || { echo "no image tagged $TAG in gtmlab-agent"; exit 1; }
terraform apply -auto-approve -var "image_tag=$TAG" "$@"
# the service ignores task_definition changes (CD owns them, ADR-0010), so roll it explicitly
aws ecs update-service --cluster "$(terraform output -raw cluster)" --service "$(terraform output -raw service)" \
  --task-definition "$(terraform output -raw task_definition_arn)" >/dev/null
aws ecs wait services-stable --cluster "$(terraform output -raw cluster)" --services "$(terraform output -raw service)"
URL=$(terraform output -raw api_url)
echo "rolled back to $TAG -> $URL"
curl -fsS "$URL/health" && echo
