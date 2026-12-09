#!/bin/sh
set -eu
printf '%s\n' 'WARNING: This permanently deletes demo operational rows and ALL GreenMail messages.' >&2
if [ "$#" -ne 1 ] || [ "$1" != "--yes" ]; then
  printf '%s\n' 'No changes made. Confirm with: make demo-reset ARGS=--yes' >&2
  exit 2
fi
cd "$(dirname "$0")/.."
env_file=infra/.env.example
if [ -f infra/.env ]; then env_file=infra/.env; fi
compose() { MSYS_NO_PATHCONV=1 docker compose --env-file "$env_file" -f infra/docker-compose.yml "$@"; }
# Run only while the demo is idle: do not reset during an approval or workflow.
# Pause triggers during the short purge/transaction, preserving active workflows.
paused=no
cleanup() { if [ "$paused" = yes ]; then compose unpause n8n >/dev/null; fi; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
compose pause n8n >/dev/null
paused=yes
compose exec -T backend python /demo/scripts/reset_demo.py --yes
