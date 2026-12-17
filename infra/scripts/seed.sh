#!/usr/bin/env bash
# Seed the cloud DB with demo teams and staff. Codes are random per run (the repo's seed_dev.sql codes
# are public, so they never go to the cloud) and printed once here; nothing keeps them in plain
# text (the DB stores hashes). Rerunning rotates them and revokes the old sessions. The organizer
# is not seeded here: its long code comes from rotate-organizer-code.sh. Runs as a one-off Fargate
# task with the service's network and secrets, since RDS has no public endpoint.
set -euo pipefail
export AWS_PAGER=""
cd "$(dirname "$0")/.."
export AWS_REGION=$(terraform output -raw region) # the CLI default may be another region
# finite read: `tr </dev/urandom | head` dies of SIGPIPE under pipefail
# 8 characters, no 0/O, 1/I/L (same alphabet as agent/src/gtmlab_agent/codes.py)
code() { head -c 512 /dev/urandom | LC_ALL=C tr -dc 'A-HJKMNP-Z2-9' | cut -c1-8; }

SQL="insert into team (id, code, name) values"
LINES=()
for i in $(seq 1 10); do  # 10 teams (spec 004 FR-14)
  c=$(code); SQL+=" ('team-$i','$c','Equipo $i'),"; LINES+=("Equipo $i: $c")
done
# the 11th team is for the dry run (`make cloud-verify`); its data stays, so real teams never use it
c=$(code); SQL+=" ('team-ensayo','$c','Equipo Ensayo'),"; LINES+=("Equipo Ensayo: $c")
SQL="${SQL%,} on conflict (id) do update set code = excluded.code, code_hash = null, session_version = team.session_version + 1; insert into staff (id, role, code, name) values"
for s in "juror-1 juror Jurado 1" "juror-2 juror Jurado 2" "mentor-1 mentor Mentor 1"; do
  read -r id role name <<<"$s"; c=$(code); SQL+=" ('$id','$role','$c','$name'),"; LINES+=("$name ($role): $c")
done
SQL="${SQL%,} on conflict (id) do update set code = excluded.code, code_hash = null, session_version = staff.session_version + 1;"

NET=$(terraform output -json task_network)
OVERRIDES=$(jq -n --arg sql "$SQL" '{containerOverrides:[{name:"agent",
  command:["python","-m","gtmlab_agent.admin_cli","seed-sql"],
  environment:[{name:"SEED_SQL",value:$sql}]}]}')
NETCFG=$(jq -n --argjson n "$NET" '{awsvpcConfiguration:{subnets:$n.subnets,securityGroups:$n.security_groups,assignPublicIp:"ENABLED"}}')
CLUSTER=$(terraform output -raw cluster)
TASK=$(aws ecs run-task --cluster "$CLUSTER" --launch-type FARGATE \
  --task-definition "$(terraform output -raw task_definition_family)" \
  --network-configuration "$NETCFG" --overrides "$OVERRIDES" --query 'tasks[0].taskArn' --output text)
aws ecs wait tasks-stopped --cluster "$CLUSTER" --tasks "$TASK"
EXIT=$(aws ecs describe-tasks --cluster "$CLUSTER" --tasks "$TASK" --query 'tasks[0].containers[0].exitCode' --output text)
[ "$EXIT" = "0" ] || { echo "seed task failed (exit $EXIT); see CloudWatch /gtmlab/agent"; exit 1; }
echo "Seeded. Login codes (shown once; a rerun rotates them):"
printf '  %s\n' "${LINES[@]}"
echo "Organizer: run infra/scripts/rotate-organizer-code.sh (make cloud-organizer-code)."
