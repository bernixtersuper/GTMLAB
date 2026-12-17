#!/usr/bin/env bash
# Seed the cloud DB with demo teams and staff. Codes are random per run (the repo's seed_dev.sql codes
# are public, so they never go to the cloud) and printed once here. Codes are generated and hashed
# on this machine: the task gets only hashes (lib-codes.sh), so no plain code reaches ECS, CloudTrail
# or CloudWatch, and the DB stores hashes. Rerunning rotates them and revokes the old sessions. The
# organizer is not seeded here: its long code comes from rotate-organizer-code.sh. Runs as a one-off
# Fargate task with the service's network and secrets, since RDS has no public endpoint.
set -euo pipefail
export AWS_PAGER=""
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE/.."
export AWS_REGION=$(terraform output -raw region) # the CLI default may be another region
# shellcheck source=lib-codes.sh
source "$HERE/lib-codes.sh"
load_pepper

ROWS_T=()
ROWS_S=()
LINES=()
add_team() { # id name
  local c h; c=$(gen_code); h=$(hash_code "$c")
  ROWS_T+=("('$1','$h','${c: -2}','$2')"); LINES+=("$2: $c")
}
for i in $(seq 1 10); do add_team "team-$i" "Equipo $i"; done  # 10 teams (spec 004 FR-14)
# the 11th team is for the dry run (`make cloud-verify`); its data stays, so real teams never use it
add_team team-ensayo "Equipo Ensayo"
for s in "juror-1 juror Jurado 1" "juror-2 juror Jurado 2" "mentor-1 mentor Mentor 1"; do
  read -r id role name <<<"$s"; c=$(gen_code); h=$(hash_code "$c")
  ROWS_S+=("('$id','$role','$h','${c: -2}','$name')"); LINES+=("$name ($role): $c")
done
join() { local IFS=,; echo "$*"; }
SQL="insert into team (id, code_hash, code_hint, name) values $(join "${ROWS_T[@]}") on conflict (id) do update set code_hash = excluded.code_hash, code_hint = excluded.code_hint, code = null, session_version = team.session_version + 1;"
SQL+=" insert into staff (id, role, code_hash, code_hint, name) values $(join "${ROWS_S[@]}") on conflict (id) do update set code_hash = excluded.code_hash, code_hint = excluded.code_hint, code = null, session_version = staff.session_version + 1;"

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
