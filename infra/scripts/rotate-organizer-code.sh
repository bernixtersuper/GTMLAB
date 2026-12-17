#!/usr/bin/env bash
# Create or rotate the organizer (main admin) code. This is the only way to do it: the organizer is
# not managed through the API, so a stolen team or juror session cannot reach it.
#
# Generates a 20-character code (CSPRNG, no 0/O, 1/I/L), grouped XXXX-XXXX-XXXX-XXXX-XXXX. The DB
# keeps only its hash (a one-off Fargate task, like seed.sh, that receives the hash only: the plain
# code never enters ECS overrides, CloudTrail or CloudWatch) and existing organizer sessions stop
# working. The plain code goes to Secrets Manager (gtmlab/organizer-code) so the owner can recover
# it, and is printed once here. No other code is kept in plain text.
#
#   aws secretsmanager get-secret-value --region sa-east-1 --secret-id gtmlab/organizer-code \
#     --query SecretString --output text
set -euo pipefail
export AWS_PAGER=""
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE/.."
AWS_REGION=$(terraform output -raw region)
export AWS_REGION

# shellcheck source=lib-codes.sh
source "$HERE/lib-codes.sh"
load_pepper

# finite read: `tr </dev/urandom | head` dies of SIGPIPE under pipefail
RAW=$(head -c 1024 /dev/urandom | LC_ALL=C tr -dc 'A-HJKMNP-Z2-9' | cut -c1-20)
[ "${#RAW}" -eq 20 ] || { echo "could not read enough random bytes"; exit 1; }
CODE="${RAW:0:4}-${RAW:4:4}-${RAW:8:4}-${RAW:12:4}-${RAW:16:4}"
SECRET=$(terraform output -raw organizer_code_secret)
CODE_HASH=$(hash_code "$CODE")

NET=$(terraform output -json task_network)
# only the hash (and the last two characters) travel; the plain code stays on this machine
OVERRIDES=$(jq -n --arg h "$CODE_HASH" --arg hint "${CODE: -2}" '{containerOverrides:[{name:"agent",
  command:["python","-m","gtmlab_agent.admin_cli","organizer-code"],
  environment:[{name:"ORGANIZER_CODE_HASH",value:$h},{name:"ORGANIZER_CODE_HINT",value:$hint}]}]}')
NETCFG=$(jq -n --argjson n "$NET" '{awsvpcConfiguration:{subnets:$n.subnets,securityGroups:$n.security_groups,assignPublicIp:"ENABLED"}}')
CLUSTER=$(terraform output -raw cluster)
TASK=$(aws ecs run-task --cluster "$CLUSTER" --launch-type FARGATE \
  --task-definition "$(terraform output -raw task_definition_family)" \
  --network-configuration "$NETCFG" --overrides "$OVERRIDES" --query 'tasks[0].taskArn' --output text)
aws ecs wait tasks-stopped --cluster "$CLUSTER" --tasks "$TASK"
EXIT=$(aws ecs describe-tasks --cluster "$CLUSTER" --tasks "$TASK" --query 'tasks[0].containers[0].exitCode' --output text)
[ "$EXIT" = "0" ] || { echo "organizer task failed (exit $EXIT); see CloudWatch /gtmlab/agent. The old code still works."; exit 1; }
echo "Organizer code set (older organizer sessions are closed). Write it down:"
echo
echo "  $CODE"
echo
# the code goes to Secrets Manager through a 0600 file, not through argv (`ps`)
umask 077
TMP=$(mktemp)
trap 'rm -f "$TMP"' EXIT
printf '%s' "$CODE" >"$TMP"
aws secretsmanager put-secret-value --secret-id "$SECRET" --secret-string "file://$TMP" >/dev/null \
  || { echo "Could not store it in $SECRET: keep the code above, it is active."; exit 1; }
echo "Also stored in Secrets Manager ($SECRET)."
