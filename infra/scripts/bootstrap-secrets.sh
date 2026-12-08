#!/usr/bin/env bash
# Makes sure every secret exists in Secrets Manager. Missing ones are created,
# existing ones are left alone. Secret values travel via stdin, never argv.
#
# Exit codes: 0 = nothing changed, 3 = a DB password changed (restart the apps).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/../.."

sm()      { docker compose exec -T localstack awslocal secretsmanager "$@"; }
psql_su() { docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U postgres -q; }
exists()  { sm describe-secret --secret-id "$1" >/dev/null 2>&1; }
rand()    { openssl rand -hex 32; }
log()     { echo "[bootstrap] $*"; }

db_changed=0

# ensure_db_secret <secret-id> <role> <database>
ensure_db_secret() {
  local id=$1 role=$2 db=$3 pw
  if exists "$id"; then log "$id ok"; return; fi
  pw=$(rand)
  # Postgres first: a secret pointing at a password that isn't set is worse than none.
  printf "ALTER ROLE \"%s\" WITH PASSWORD '%s';\n" "$role" "$pw" | psql_su
  printf '{"engine":"postgres","host":"postgres","port":5432,"username":"%s","password":"%s","dbname":"%s"}' \
    "$role" "$pw" "$db" | sm create-secret --name "$id" --secret-string file:///dev/stdin >/dev/null
  log "$id created"
  db_changed=1
}

# ensure_api_key <secret-id>
ensure_api_key() {
  local id=$1
  if exists "$id"; then log "$id ok"; return; fi
  rand | tr -d '\n' | sm create-secret --name "$id" --secret-string file:///dev/stdin >/dev/null
  log "$id created"
}

ensure_db_secret payflow/db payflow payflow
ensure_db_secret provider-sim/db provider provider
# Key issued by provider-sim to its client "payflow". Both services read it:
# payflow sends it, provider-sim verifies it.
ensure_api_key provider-sim/api-keys/payflow

[[ $db_changed == 1 ]] && exit 3 || exit 0
