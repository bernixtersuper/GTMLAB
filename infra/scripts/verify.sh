#!/usr/bin/env bash
# Post-deploy check for spec 003 (T-50): the market is loaded and a dry-run launch runs through the
# engine. Writes one launch for the dry-run team `team-ensayo` ("Equipo Ensayo"); that data stays.
#
#   verify.sh                      URL from Terraform, codes from Secrets Manager (gtmlab/demo-codes)
#   API_URL=http://localhost:8030 ORG_CODE=ORG001 TEAM_CODE=EQ1A2B verify.sh      against a local stack
set -euo pipefail
export AWS_PAGER=""
cd "$(dirname "$0")/.."

if [ -z "${API_URL:-}" ] || [ -z "${ORG_CODE:-}" ] || [ -z "${TEAM_CODE:-}" ]; then
  export AWS_REGION=$(terraform output -raw region)
  API_URL=${API_URL:-$(terraform output -raw api_url)}
  CODES=$(aws secretsmanager get-secret-value --secret-id "$(terraform output -raw demo_codes_secret)" \
    --query SecretString --output text)
  ORG_CODE=${ORG_CODE:-$(sed -n 's/^Organización 1 (organizer): //p' <<<"$CODES")}
  TEAM_CODE=${TEAM_CODE:-$(sed -n 's/^Equipo Ensayo: //p' <<<"$CODES")}
fi
[ -n "$ORG_CODE" ] && [ -n "$TEAM_CODE" ] || { echo "missing codes: run make cloud-seed first"; exit 1; }

ok() { printf 'ok   %s\n' "$*"; }
die() { printf 'FAIL %s\n' "$*" >&2; exit 1; }
req() { # req METHOD PATH TOKEN [JSON]: prints the body, fails on HTTP >= 400
  local out code
  out=$(curl -sS -w '\n%{http_code}' -X "$1" "$API_URL$2" -H "Authorization: Bearer $3" \
    -H 'Content-Type: application/json' ${4:+-d "$4"}) || die "$1 $2: no response"
  code=${out##*$'\n'}; out=${out%$'\n'*}
  [ "$code" -lt 400 ] || die "$1 $2 -> $code $out"
  printf '%s' "$out"
}
login() { curl -fsS -X POST "$API_URL/auth/login" -H 'Content-Type: application/json' \
  -d "$(jq -n --arg c "$1" '{code:$c}')" | jq -r .token; }

curl -fsS "$API_URL/health" | jq -e '.status == "ok"' >/dev/null || die "/health"
ok "health $API_URL"

ORG=$(login "$ORG_CODE"); [ -n "$ORG" ] && [ "$ORG" != null ] || die "organizer login"
ZONES=$(req GET /organizer/market/catalog "$ORG" | jq '.zones | length')
[ "$ZONES" -gt 0 ] || die "market catalog has no zones"
N=$(req POST /organizer/market/query "$ORG" '{}' | jq '.total // .n // .count // empty')
[ "${N:-0}" = 10000 ] || die "market query returned ${N:-nothing} personas, expected 10000"
ok "market loaded: $N personas, $ZONES zones"

TEAM=$(login "$TEAM_CODE"); [ -n "$TEAM" ] && [ "$TEAM" != null ] || die "team login"
W=$(req GET /launches/window "$TEAM")
if [ "$(jq -r .launches_done <<<"$W")" -gt 0 ]; then
  ok "dry-run team already launched ($(jq -r .launches_done <<<"$W") done); nothing to do"
  exit 0
fi
[ "$(jq -r .can_launch <<<"$W")" = true ] || die "the dry-run team can't launch now (window closed or already used): $W"

CANVAS='{"fields":{"name":"Hablá Ya","problem":"Aprender inglés para trabajar es caro y las clases grupales aburren.",
"value_prop":"Clases de conversación en inglés por videollamada, 30 minutos, con profes nativos.",
"icp":"Jóvenes de 22 a 35 que trabajan y necesitan inglés para conseguir un mejor trabajo.",
"price_usd":40,"pricing_model":"suscripción mensual","card_fee_pct":6,"variable_cost_usd":18,
"zones":["CABA","GBA Sur"],"channels":["Anuncios en Instagram"]}}'
req POST /form "$TEAM" "$CANVAS" >/dev/null
[ -n "$(req GET /vertical "$TEAM" | jq -r '.vertical // empty')" ] || req POST /vertical "$TEAM" '{"vertical_id":"a"}' >/dev/null
L=$(req POST /launches "$TEAM" '{"instagram_usd":300}')
T=$(jq .traction <<<"$L")
jq -e '.engine_version | startswith("003-")' <<<"$T" >/dev/null || die "traction has no 003 engine_version: $T"
jq -e '.reach > 0 and .clicks > 0' <<<"$T" >/dev/null || die "launch reached nobody: $T"
ok "launch ran through the engine: $(jq -r '"\(.engine_version) reach \(.reach) clicks \(.clicks) buyers \(.buyers) CAC \(.cac)"' <<<"$T")"
ORG_AGENT=$(req GET /organizer/agent "$ORG" || true)
[ -z "$ORG_AGENT" ] || ok "agent status: $(jq -c . <<<"$ORG_AGENT")"
