#!/bin/sh
set -eu

# Avoid Git Bash rewriting container paths on Windows.
export MSYS_NO_PATHCONV=1

if [ "${1:-}" != "--container" ]; then
  cd "$(dirname "$0")/.."
  env_file=infra/.env.example
  if [ -f infra/.env ]; then env_file=infra/.env; fi
  compose() { docker compose --env-file "$env_file" -f infra/docker-compose.yml "$@"; }
  # Run administrative CLI processes without competing with the server's 512 MiB budget.
  compose stop n8n
  trap 'compose up -d --wait n8n' EXIT
  compose run --rm --no-deps -T -e GSS_REFRESH_CREDENTIALS="${GSS_REFRESH_CREDENTIALS:-0}" --entrypoint sh n8n /gss-n8n/import.sh --container
  exit
fi

umask 077
temporary=$(mktemp -d)
trap 'rm -f "$temporary/existing.json" "$temporary/credentials.json" "$temporary/export.log"; rmdir "$temporary"' EXIT
if ! n8n export:credentials --all --output="$temporary/existing.json" >"$temporary/export.log" 2>&1; then
  if grep -q "No credentials found with specified filters" "$temporary/export.log"; then
    printf '[]' >"$temporary/existing.json"
  else
    cat "$temporary/export.log" >&2
    exit 1
  fi
fi
node --input-type=module - "$temporary" <<'JS'
import fs from 'node:fs';
import { randomBytes } from 'node:crypto';
const directory = process.argv[2];
const existingPath = directory + '/existing.json';
const existing = fs.existsSync(existingPath) ? JSON.parse(fs.readFileSync(existingPath, 'utf8')) : [];
const present = new Set(existing.map(item => item.id));
const password = process.env.GREENMAIL_PASSWORD || randomBytes(18).toString('base64url');
const credentials = ['Sales', 'Ops', 'Docs'].map(label => ({
  id: 'gssImap' + label,
  name: 'GreenMail ' + label,
  type: 'imap',
  data: {
    user: label.toLowerCase(), password,
    host: process.env.IMAP_HOST || 'greenmail',
    port: Number(process.env.IMAP_PORT || 3143), secure: false,
    allowUnauthorizedCerts: false,
  },
}));
credentials.push({
  id: 'gssSmtp', name: 'GreenMail SMTP', type: 'smtp',
  data: {
    user: '', password: '', host: process.env.SMTP_HOST || 'greenmail',
    port: Number(process.env.SMTP_PORT || 3025), secure: false, disableStartTls: true,
  },
}, {
  id: 'gssBackendApi', name: 'GSS Backend API', type: 'httpHeaderAuth',
  data: {name: 'X-API-Key', value: process.env.API_KEY},
});
if (!process.env.API_KEY) throw new Error('API_KEY is required in the n8n container');
fs.writeFileSync(directory + '/credentials.json',
  JSON.stringify(credentials.filter(item => !present.has(item.id) || process.env.GSS_REFRESH_CREDENTIALS === '1')));
JS
if node -e 'process.exit(JSON.parse(require("fs").readFileSync(process.argv[1])).length ? 0 : 1)' "$temporary/credentials.json"; then
  n8n import:credentials --input="$temporary/credentials.json"
else
  echo "Existing GSS credentials preserved."
fi

n8n import:workflow --separate --input=/workflows
for workflow_id in gssWf8Error gssWf2Understand gssWf6SendReply gssWf7Scheduler gssWf1Ingest; do
  n8n publish:workflow --id="$workflow_id"
done
echo "Published WF1, WF2, WF6, WF7, and WF8."
