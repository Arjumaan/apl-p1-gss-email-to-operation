#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
for workflow in n8n/workflows/*.json; do
  if [ -f "$workflow" ]; then
    docker compose -f infra/docker-compose.yml exec -T n8n n8n import:workflow --input="/workflows/${workflow##*/}"
  fi
done
