#!/usr/bin/env bash
# The USD 100 budget filters on project=gtmlab. AWS lists a tag key for activation only after a tagged
# resource has been billed (up to 24 h after the first apply), so rerun this until it succeeds.
set -euo pipefail
export AWS_PAGER=""
aws ce update-cost-allocation-tags-status --cost-allocation-tags-status TagKey=project,Status=Active \
  --query 'Errors' --output text | grep -q . && { echo "tag 'project' not billable yet; retry tomorrow"; exit 1; }
echo "cost allocation tag 'project' active"
