#!/usr/bin/env bash
# Reset the event data on the EXISTING stack after the prod rehearsal (issue #156). No Terraform, no
# image change: snapshot, wipe event tables with a one-off ECS task, roll the service, reseed, verify.
#
#   CONFIRM=wipe-event-data infra/scripts/reset-event-data.sh      (or: make cloud-reset CONFIRM=wipe-event-data)
#
# Refuses unless CONFIRM is set, the AWS account is 979627728565 and the cluster, service and DB are
# gtmlab*, and on or after the event start (2026-12-18T18:00-03:00) unless FORCE_DURING_EVENT=1.
# What is wiped and kept: agent/src/gtmlab_agent/reset.py. Rollback point: the gtmlab-pre-reset-* snapshot
# (restore steps in infra/RUNBOOK-003.md).
set -euo pipefail
export AWS_PAGER=""
cd "$(dirname "$0")/.."

EXPECTED_ACCOUNT=979627728565
EVENT_START_UTC="2026-12-18T21:00:00Z" # 2026-12-18T18:00-03:00

die() { printf 'refused: %s\n' "$*" >&2; exit 1; }

[ "${CONFIRM:-}" = "wipe-event-data" ] || die "set CONFIRM=wipe-event-data to wipe the event data of the deployed stack"

# RESET_NOW_UTC only exists so the guard can be tested; leave it unset.
NOW_UTC=${RESET_NOW_UTC:-$(date -u +%Y-%m-%dT%H:%M:%SZ)}
if [[ ! "$NOW_UTC" < "$EVENT_START_UTC" ]] && [ "${FORCE_DURING_EVENT:-}" != "1" ]; then
  die "it is $NOW_UTC, on or after the event start ($EVENT_START_UTC). FORCE_DURING_EVENT=1 overrides it"
fi

AWS_REGION=$(terraform output -raw region)
export AWS_REGION
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
CLUSTER=$(terraform output -raw cluster)
SERVICE=$(terraform output -raw service)
FAMILY=$(terraform output -raw task_definition_family)
DB_ID=gtmlab # aws_db_instance.identifier in data.tf
DB_NAME=$(aws rds describe-db-instances --db-instance-identifier "$DB_ID" --query 'DBInstances[0].DBName' --output text)

cat <<INFO
This will WIPE the event data (teams, staff, decisions, launches, chat state, LLM spend) of:
  account   $ACCOUNT
  region    $AWS_REGION
  cluster   $CLUSTER
  service   $SERVICE
  task def  $FAMILY
  database  $DB_NAME on $DB_ID
Kept: schema, migrations table, personas, checkpoint and case definitions.
INFO

[ "$ACCOUNT" = "$EXPECTED_ACCOUNT" ] || die "account $ACCOUNT is not $EXPECTED_ACCOUNT"
for v in "$CLUSTER" "$SERVICE" "$FAMILY" "$DB_ID" "$DB_NAME"; do
  [[ "$v" == gtmlab* ]] || die "'$v' is not a gtmlab* resource"
done

# 1. rollback point
SNAP="gtmlab-pre-reset-$(date -u +%Y%m%d-%H%M%S)"
echo "== snapshot $SNAP (waits until available)"
./scripts/snapshot.sh "$SNAP"

# 2. wipe, as the owner role the task already runs with (GTMLAB_DATABASE_URL secret)
echo "== wipe"
NET=$(terraform output -json task_network)
NETCFG=$(jq -n --argjson n "$NET" '{awsvpcConfiguration:{subnets:$n.subnets,securityGroups:$n.security_groups,assignPublicIp:"ENABLED"}}')
OVERRIDES='{"containerOverrides":[{"name":"agent","command":["python","-m","gtmlab_agent.reset"]}]}'
TASK=$(aws ecs run-task --cluster "$CLUSTER" --launch-type FARGATE --task-definition "$FAMILY" \
  --network-configuration "$NETCFG" --overrides "$OVERRIDES" --query 'tasks[0].taskArn' --output text)
aws ecs wait tasks-stopped --cluster "$CLUSTER" --tasks "$TASK"
EXIT=$(aws ecs describe-tasks --cluster "$CLUSTER" --tasks "$TASK" --query 'tasks[0].containers[0].exitCode' --output text)
[ "$EXIT" = "0" ] || { echo "wipe task failed (exit $EXIT); the transaction rolled back. See CloudWatch /gtmlab/agent. Snapshot: $SNAP" >&2; exit 1; }
echo "wiped"

# 3. restart so the service reloads in-memory state (cases, market version); same task definition
echo "== restart $SERVICE"
aws ecs update-service --cluster "$CLUSTER" --service "$SERVICE" --force-new-deployment >/dev/null
aws ecs wait services-stable --cluster "$CLUSTER" --services "$SERVICE"
URL=$(terraform output -raw api_url)
curl -fsS "$URL/health" && echo

# 4. new team and staff codes and a new organizer code (printed once), then the post-deploy checks
echo "== seed"
./scripts/seed.sh
echo "== organizer code (the reset removed the organizer; Secrets Manager stays in sync)"
./scripts/rotate-organizer-code.sh
echo "== verify"
./scripts/verify.sh
echo "reset done. Rollback point: snapshot $SNAP"
