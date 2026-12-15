# GSS Email-to-Operations

Synthetic freight-forwarding emails become department tasks, tracked references
and replies that require human approval. The dashboard includes department
boards, approvals, Needs Review, a branch display and manager metrics.

## Synthetic data only

No real client data may be used in this repository or its demo workflows.
Use only fictional emails, customers and shipment details. Never commit real
emails, attachments, credentials or tokens. Keep local secrets in the ignored
`infra/.env`; only the placeholder `.env.example` belongs in Git.

## Five-minute quick start

Prerequisites: Docker with Linux containers, Compose v2.24+, GNU Make and a POSIX
shell (Git Bash on Windows). First image/model downloads can take longer than
five minutes. Run commands from the repository root. On Windows, add
`C:\Program Files (x86)\GnuWin32\bin` to PATH if needed.

Copy `infra/.env.example` to `infra/.env` **only if no local file exists**.
For the repeatable offline demo, set these entries in the ignored local file:

```dotenv
LLM_MODE=mock
DEMO_TIME_SCALE=1440
```

Keep the remaining template values. Existing files may contain private credentials;
edit the two entries rather than replacing the file.

```sh
make up
make seed
sh n8n/import.sh
curl --fail http://localhost:8000/health
```

Open [n8n](http://localhost:5678), create its local owner account on first use,
and confirm WF1, WF2, WF6, WF7 and WF8 are published. Modern n8n uses owner-account
authentication; legacy basic-auth variables are ignored. Import preserves existing
credentials; [manual recovery steps](n8n/README.md) are provided.

Open the [dashboard](http://localhost:5173), sign in as `admin@gss.test` with
the synthetic password `GssDemo123!`, then send the fixtures:

```sh
docker compose --env-file infra/.env -f infra/docker-compose.yml exec -T backend \
  python /demo/scripts/send_samples.py --count 10 --delay 2
```

Expected for the first ten fixtures: 10 emails, 8 department tasks and 8 pending
drafts. The two information emails create no task or draft. Nothing replies
until you approve a draft.

The corpus contains 100 labelled synthetic emails in the repository format
(labels.classification and labels.fields), with stable Message-ID and key
values, eight threaded replies and four expected Needs Review cases. Sending
all 100 in mock mode produces 91 tasks/drafts, five information messages and
four review cases.

## Architecture

```mermaid
flowchart LR
    S[Synthetic customer] -->|SMTP| G[GreenMail]
    G -->|IMAP| N[n8n WF1 / WF2]
    N -->|API key: idempotent steps| B[FastAPI]
    B <--> P[(PostgreSQL 16)]
    B --> R[Rules before LLM]
    R --> L[Host Ollama / compatible API / mock]
    U[Human reviewer: React dashboard] -->|JWT: approve / edit / reject| B
    B -->|Approved draft only| W[n8n WF6]
    W -->|One durable send claim| B
    W -->|SMTP, no automatic replay| G
    G -->|Approved reply| S
    T[n8n WF7: every minute] -->|Scheduler tick| B
    B --> D[Boards / branch display / manager]
```

Business logic and audit logging live in Python. n8n stays a thin, visible
orchestrator. The five default containers have memory limits totalling 1,664 MiB;
the model runs separately on the host. Published ports bind to loopback:
dashboard 5173, backend 8000, n8n 5678, SMTP 3025 and IMAP 3143.

## Commands

| Target | Purpose |
| --- | --- |
| `make up` | Build and wait for the default services. |
| `make down` | Stop services, preserving named volumes. |
| `make logs` | Follow service logs. |
| `make seed` | Migrate and seed 7 departments, 3 mailboxes, 6 users and 12 SLA rules. |
| `make test` | Disposable PostgreSQL integration tests, script tests and dashboard build. |
| `make eval LLM_MODE=mock` | Check the harness; write eval_report.md; fail below 85% accuracy. |
| `make eval LLM_MODE=ollama ARGS="--limit 3"` | Evaluate the configured real model without database access. |
| `make demo-reset ARGS=--yes` | Delete operational data, counters and all GreenMail mail. |
| `make demo-test ARGS=--yes` | Reset, send ten fixtures, verify routing/approval and attempt duplicate delivery. |
| `make api-types` | Generate TypeScript API types from backend OpenAPI. |
| `make psql` | Open the PostgreSQL shell. |

Reset and live tests require an idle synthetic stack and refuse to run without
`--yes`. Reset preserves mailbox identity/UIDs. WF1 uses UNSEEN with mark-read and
disables stored UID checkpoints so GreenMail restarts cannot skip new mail. Run the demo test twice as the release rehearsal; it checks actual
recipient inboxes and concurrent webhook replays without a pipeline shortcut.

## Delivery and failure handling

Pending and rejected drafts cannot pass the send guard or sent callback.
Approval commits before the n8n request. Connection failures retry three times
with 250/500 ms backoff; each webhook attempt has a 10-second timeout.
Failure returns 502 while preserving approval; the UI offers Retry.

Before returning SMTP content, the guard commits a permanent
`draft.delivery_claimed` audit entry under the email row lock. Only one workflow
receives send permission. After a claim, automated resend is blocked even if
the SMTP result or callback is lost. Inspect n8n and the recipient inbox; after
confirmed delivery retry **only** `/pipeline/mark-sent`. Never retry the SMTP node
or clear its claim. SMTP and PostgreSQL do not share a transaction: preventing
duplicates takes precedence over automatically recovering uncertain delivery.

LLM clients retry invalid JSON once and transient connect/429/502/503/504 failures
with backoff inside a shared 60-second request budget. Model read timeouts
immediately become Needs Review without another minute-long inference retry.
n8n retries safe pipeline HTTP steps three times; SMTP and send-permission
nodes deliberately have no automatic retries.

## Models and the live demo

Choose `LLM_MODE`, `LLM_BASE_URL` and `LLM_MODEL` through local environment
settings, then recreate the backend with `make up`. Run `make eval` before using
a changed model; mock accuracy measures fixture lookup, not real model quality.
Warm a real local model with `sh scripts/check_llm.sh --local --mode ollama`.
In PowerShell, invoke Git Bash explicitly when `sh` is not on PATH:

```powershell
& 'C:\Program Files\Git\bin\sh.exe' scripts/check_llm.sh --local --mode ollama
```

The [dataset, classification and board verification report](docs/DATASET_AND_CLASSIFICATION_REPORT.md)
contains per-task command output, the full real-model before/after comparison,
and the remaining verification limits.

See the [ten-minute runbook and offline fallback](docs/DEMO_RUNBOOK.md),
[dashboard guide](dashboard/README.md), [API contracts](AGENTS.md), and
[protected tunnel guide](docs/TUNNEL.md). The tunnel is optional; external
Access/DNS verification remains pending. No protected-tunnel success is claimed.

Staff: `sales.staff@gss.test`, `docs.staff@gss.test`.
Managers: `ops.manager@gss.test`, `sales.manager@gss.test`.
Admins: `admin@gss.test`, `backup.admin@gss.test`.
All use the synthetic password above. JWTs expire after eight hours.
Keep credentials/tokens in ignored local configuration. Synthetic data only.
