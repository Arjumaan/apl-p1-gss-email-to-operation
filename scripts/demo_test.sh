#!/bin/sh
set -eu
if [ "$#" -ne 1 ] || [ "$1" != "--yes" ]; then
  echo 'WARNING: deletes demo operational data and ALL GreenMail messages.' >&2
  echo 'No changes made. Confirm with: make demo-test ARGS=--yes' >&2
  exit 2
fi
cd "$(dirname "$0")/.."
env_file=infra/.env.example
if [ -f infra/.env ]; then env_file=infra/.env; fi
export MSYS_NO_PATHCONV=1
compose() { docker compose --env-file "$env_file" -f infra/docker-compose.yml "$@"; }
# Fail before deleting anything if a required service is unavailable.
compose exec -T backend python /demo/scripts/demo_e2e.py --preflight
sh scripts/reset_demo.sh --yes
compose exec -T backend python /demo/scripts/demo_e2e.py --verify --count "${DEMO_SAMPLE_COUNT:-10}"
