#!/usr/bin/env bash
# Manual RDS snapshot to roll back to before a deploy that runs new migrations (spec 003 T-50).
# Usage: snapshot.sh [name]   default gtmlab-pre-003-<UTC date-time>
# A restore creates a NEW instance (RDS can't restore in place); see infra/RUNBOOK-003.md.
set -euo pipefail
export AWS_PAGER=""
cd "$(dirname "$0")/.."
export AWS_REGION=$(terraform output -raw region)
NAME=${1:-gtmlab-pre-003-$(date -u +%Y%m%d-%H%M)}
aws rds create-db-snapshot --db-instance-identifier gtmlab --db-snapshot-identifier "$NAME" \
  --tags Key=project,Value=gtmlab >/dev/null
aws rds wait db-snapshot-available --db-snapshot-identifier "$NAME"
echo "snapshot $NAME available"
