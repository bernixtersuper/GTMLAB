#!/usr/bin/env bash
# Shared by seed.sh and rotate-organizer-code.sh (source it). Codes are generated and hashed on the
# operator's machine, so the one-off ECS task only ever gets hashes: nothing secret appears in
# `run-task` overrides (CloudTrail, DescribeTasks), in CloudWatch or in `ps`. The pepper is the
# service's JWT secret (agent/src/gtmlab_agent/codes.py), read from Secrets Manager and given to
# python on stdin, never on a command line.

# 8-character team and staff codes, no 0/O, 1/I/L. Finite read: `tr </dev/urandom | head` dies of
# SIGPIPE under pipefail.
gen_code() { head -c 512 /dev/urandom | LC_ALL=C tr -dc 'A-HJKMNP-Z2-9' | cut -c1-8; }

load_pepper() {
  PEPPER=$(aws secretsmanager get-secret-value --secret-id gtmlab/jwt-secret --query SecretString --output text)
  [ -n "$PEPPER" ] || { echo "could not read gtmlab/jwt-secret"; exit 1; }
}

# hash_code CODE: HMAC-SHA256 hex of the normalised code (upper case, no spaces or dashes)
hash_code() {
  printf '%s\n%s\n' "$PEPPER" "$1" | python3 -c '
import hashlib, hmac, sys
pepper, code = sys.stdin.read().split("\n")[:2]
code = "".join(code.split()).replace("-", "").upper()
print(hmac.new(pepper.encode(), code.encode(), hashlib.sha256).hexdigest())'
}
