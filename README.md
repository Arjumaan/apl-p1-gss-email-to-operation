# GSS Email-to-Operations

This scaffold runs the GSS development dashboard, FastAPI, PostgreSQL 16, GreenMail, and n8n on one machine.

## Start the stack

Install Docker with Linux containers, Docker Compose v2.24 or later, and GNU Make. Start the Docker engine, then run these commands from the repository root.

On Windows with GnuWin32 Make, add its bin directory to the current PowerShell session if needed with `$env:Path = "C:\Program Files (x86)\GnuWin32\bin;" + $env:Path`.

```sh
make up
curl http://localhost:8000/health
docker stats --no-stream
```

Open the [dashboard](http://localhost:5173) and sign in with a seeded demo account to see live department boards and approvals. Open [n8n](http://localhost:5678) to create the local owner account on first use. Modern n8n uses owner-account authentication. The Compose file passes through the requested legacy basic-auth variables, which modern releases ignore.

Compose reads the synthetic defaults from `infra/.env.example`. Copy it to `infra/.env` for local overrides. Keep database credentials in `DATABASE_URL` and `POSTGRES_PASSWORD` consistent if overriding them. The five default containers have a combined memory limit of 1,664 MiB. GreenMail accepts synthetic SMTP on localhost:3025 and IMAP on localhost:3143.

## Development commands

| Command | Action |
| --- | --- |
| `make up` | Build the images and wait for services to start. |
| `make down` | Stop the project and retain named volumes. |
| `make logs` | Follow service logs. |
| `make seed` | Apply Alembic migrations and insert synthetic demo data. |
| `make test` | Run backend and script tests against a disposable database, then build the dashboard. |
| `make eval` | Evaluate model accuracy and save eval_report.md. |
| `make demo-reset ARGS=--yes` | Purge operational rows, counters, and GreenMail messages, preserving seed tables and n8n configuration. Requires explicit confirmation. |
| `make psql` | Open a PostgreSQL shell. |

The current sample dataset contains ten labelled synthetic emails, including a threaded reply. Import and publish the n8n workflows using [the n8n guide](n8n/README.md). See [AGENTS.md](AGENTS.md) for the contracts and [the demo runbook](docs/DEMO_RUNBOOK.md) for the scaffold walkthrough.

## Demo database and login

Run `make seed` after `make up`. It applies the Alembic migration and seeds the departments, mailboxes, six users, and twelve SLA rules in an idempotent transaction. Tests create and remove a disposable PostgreSQL database and require database-creation permission.

All synthetic demo accounts use password `GssDemo123!`. Staff accounts are `sales.staff@gss.test` and `docs.staff@gss.test`. Managers are `ops.manager@gss.test` and `sales.manager@gss.test`. Administrators are `admin@gss.test` and `backup.admin@gss.test`. This resolves the task's conflicting user counts as two users per role.

POST JSON containing `email` and `password` to `/auth/login` to receive `token` and `user`. The JWT expires after eight hours. Set `JWT_SECRET` in your local `infra/.env` to a secret of at least 32 bytes for signing.

## AI services

Select `LLM_MODE=ollama`, `openai_compat`, or `mock` in `infra/.env`. Set `LLM_BASE_URL` and `LLM_MODEL` for your endpoint, then recreate the backend with `make up`. Optional `LLM_API_KEY` and Cloudflare Access variables are forwarded as request headers. The clients use a 60-second timeout and at most two generation attempts for JSON or schema failures.

Call `classify(email)`, `extract(email)`, or `draft(email, department=...)` with parsed email dictionaries. Each returns an `AIResult` containing the validated `result`, `category`, `rule_hits`, `model`, `latency_ms`, and optional `error`. A null category is the pipeline signal for Needs Review. These services return results for the pipeline to persist. Body text sent to a model is capped at 3,000 characters. Rules inspect the full email first.

The client interface takes a Pydantic model class as its `schema` argument and returns a validated dictionary. Mock fixtures use `message_id`, `subject`, `body_text`, and `labels.classification` with optional `labels.quotation` and `labels.draft`. Three synthetic fixtures are included for this task.

Run the optional three-email latency probe with `docker compose -f infra/docker-compose.yml exec -T backend python /demo/scripts/check_llm.py`. Run the opt-in model test with `docker compose -f infra/docker-compose.yml exec -T backend pytest -m real_llm --run-real-llm -q`. The regular test suite skips it.

## Pipeline API

All `/pipeline/*` requests require `X-API-Key`. Ingest accepts `message_id`, `mailbox` (or `mailbox_address`), `from`, `to`, `subject`, `body_text`, optional `in_reply_to`, `references`, timezone-aware `received_at`, and `attachment_names`. Duplicate message IDs return the original email ID without changing its content or audit history.

Pass `{email_id}` to `/pipeline/understand`, `/pipeline/reference`, `/pipeline/route`, and `/pipeline/draft`, in that order. `/pipeline/process-all` runs these steps and stops at Needs Review. Successful steps commit independently, so a later failure can be retried without duplicating earlier work. Row locks protect each email, with database uniqueness constraints as a final safeguard. Unexpected step failures roll back and record an error status with an audit entry.

SLA deadlines start at the email receipt time, with low urgency using the normal SLA. Deadlines and quotation follow-ups are divided by `DEMO_TIME_SCALE`. Information emails get a job reference and the routed status, with no task or draft.

`/pipeline/mark-sent` takes `{draft_id}` as the callback after SMTP success. It requires an approved draft, records its sent timestamp and the email done status, and schedules quotation follow-ups once per job. Draft approval and retry are exposed through the authenticated draft API described below.

## Model evaluation

Run `make eval LLM_MODE=mock` to verify the harness with ground-truth fixture lookup. Run `make eval LLM_MODE=ollama` for the configured real model. The command uses a disposable backend container with `--no-deps` and writes `eval_report.md` in the repository root. It performs no database operations.

Pass script options through `ARGS`, for example `make eval LLM_MODE=ollama ARGS="--limit 3"`. The `--model` option overrides `LLM_MODEL` for that run. Each run replaces `eval_report.md`. Exit code 1 indicates category accuracy below 85 percent. Invalid datasets or command options exit with code 2. GNU Make returns its own nonzero status when the script fails.

Dataset rows use `id`, `mailbox`, `from`, `subject`, `body`, optional `in_reply_to`, and `labels` containing `category`, `urgency`, `existing_reference`, and `fields`. Earlier fixtures with `message_id`, `body_text`, and nested `labels.classification` / `labels.quotation` are also accepted. The current dataset contains three synthetic emails, covering quotation, finance, and documentation.

The report includes category accuracy, precision and recall, a confusion matrix, per-field quotation accuracy, Needs Review share, latency, and model/mode. Classification abstentions count as category errors. Quotation extraction is scored on true quotations, with missing extraction counted as incorrect. Metrics without support show N/A. Mock scores verify the harness through label lookup. Real-model quality requires a successful run against the configured endpoint.

## Draft review and delivery

Dashboard clients authenticate with a JWT from `/auth/login`. `GET /drafts` lists pending drafts by default. Set `status` to `pending`, `approved`, `rejected`, or `sent` to filter, or use an empty status to list all drafts.

`PATCH /drafts/{id}` accepts `edited_body` while a draft is pending. Empty or null overrides fall back to the generated body. `POST /drafts/{id}/reject` rejects a pending draft. Approved and sent drafts are immutable through these editing and rejection actions.

`POST /drafts/{id}/approve` records the current user and approval timestamp, commits the approval and audit entry, and calls `N8N_SEND_WEBHOOK_URL` with `X-API-Key` and a 10-second timeout. The recipient comes from the original email sender. The subject uses one Re: prefix and contains the job reference. Both API dispatch and the n8n send guard use the same stored reply content.

When the webhook fails, the API returns 502 and preserves approval. Use `POST /drafts/{id}/retry-send` to retry an approved draft. Repeating approve leaves existing approval and delivery metadata intact and does not dispatch again. Concurrent dispatch requests receive 409 while another request is in progress. Approval commits before the network call so n8n callbacks can acquire the database row locks.

A timeout can occur after SMTP delivery. Check the draft status and n8n execution before retrying to avoid duplicate delivery. A sent draft cannot be retried. `/pipeline/mark-sent` accepts only approved drafts and returns 409 for every other status, including an already-sent draft.

## Scheduler behaviour

`POST /scheduler/tick` uses the pipeline API key and returns `{escalated, followups_created}`. An open or in-progress task escalates once its SLA grace period has elapsed, with the grace divided by DEMO_TIME_SCALE. Escalation sets priority high and records an audit entry. Follow-up tasks without an email use the job type to select the SLA.

Due quotation follow-ups create SALES tasks titled `Follow up on quotation <reference> (step N)`. Step 3 has high priority and is assigned to a SALES manager. If none exists, step 3 stays scheduled for a later tick. Job locks and a scheduler transaction lock prevent concurrent ticks or reply processing from creating duplicate follow-up tasks.

When reference linking attaches a newer customer email to the job, scheduled follow-ups are cancelled and audited. The scheduler also checks already-linked replies. A reply must be newer than the email whose sent draft started the chain and have a receipt timestamp after that send. Receipt time falls back to the email creation time. Legacy chains without a recorded send compare against the first email in the job. Cancellation applies to scheduled rows.

For an accelerated demo set `DEMO_TIME_SCALE=1440` in local `infra/.env` and recreate the backend with `make up`. One day becomes one minute, so quotation follow-ups become due at 2, 5, and 10 minutes after sending. Normal quotation task deadlines become 5 seconds, with another 1.25 seconds before escalation. The one-minute n8n schedule picks up eligible work on its next tick.

Tests inject a timezone-aware `now` callable into `process_tick`, `due_at`, and the sent callback service. The scheduler route exposes a `get_clock` dependency for API-level clock control.

## Live operations screens

See [dashboard usage](dashboard/README.md) for real task boards, email details, category correction, approvals, review, manager statistics, settings and public read-only Branch Screen links. Run frontend checks with npm run build and npm run lint in dashboard/. The Playwright smoke suite is npm run test:smoke and requires the local demo environment variables documented there.
