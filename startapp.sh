#!/usr/bin/env bash
# Runs the whole stack: Postgres + LocalStack, then provider-sim, then payflow.
#
#   ./startapp.sh [up]   build, bootstrap secrets, migrate, start (default)
#   ./startapp.sh down   stop everything (data volume is kept)
#   ./startapp.sh logs   follow logs of both apps
#   ./startapp.sh ps     show container status
#   ./startapp.sh rotate rotate the payflow -> provider-sim API key, zero downtime
set -Eeuo pipefail
cd "$(dirname "$(readlink -f "$0")")"

APPS=(provider-sim payflow)   # dependency order: payflow calls provider-sim
log() { echo "[startapp] $*"; }

# On failure: show why each container is down (exit code, OOM kill, restarts)
# and its recent logs.
diagnose() {
  trap - ERR
  log "FAILED. Container state and recent logs:" >&2
  local svc id
  for svc in localstack postgres "${APPS[@]}"; do
    id=$(docker compose ps -aq "$svc" 2>/dev/null | head -1)
    echo "===== $svc" >&2
    if [[ -z $id ]]; then echo "(no container)" >&2; continue; fi
    docker inspect -f 'status={{.State.Status}} health={{if .State.Health}}{{.State.Health.Status}}{{end}} exit={{.State.ExitCode}} oom_killed={{.State.OOMKilled}} restarts={{.RestartCount}}' "$id" >&2
    docker compose logs --no-color --tail 40 "$svc" >&2 || true
  done
}

up() {
  trap diagnose ERR

  log "starting infrastructure"
  docker compose up -d --wait postgres localstack

  log "bootstrapping secrets"
  local rc=0
  infra/scripts/bootstrap-secrets.sh || rc=$?
  [[ $rc == 0 || $rc == 3 ]] || exit "$rc"

  log "building images"
  docker compose build "${APPS[@]}"

  for app in "${APPS[@]}"; do
    log "migrating $app"
    docker compose run --rm --no-deps "$app" alembic upgrade head
  done

  if [[ $rc == 3 ]]; then
    log "DB credentials changed; restarting running apps"
    docker compose restart "${APPS[@]}" 2>/dev/null || true
  fi

  log "starting apps"
  docker compose up -d --wait "${APPS[@]}"
  docker compose ps
  log "payflow      -> http://127.0.0.1:8021  (docs: /docs)"
  log "provider-sim -> http://127.0.0.1:8022  (docs: /docs)"
}

case "${1:-up}" in
  up)     up ;;
  down)   docker compose down ;;
  logs)   docker compose logs -f "${APPS[@]}" ;;
  ps)     docker compose ps ;;
  rotate) docker compose run --rm --build rotator ;;
  *)      echo "usage: $0 [up|down|logs|ps|rotate]" >&2; exit 2 ;;
esac
