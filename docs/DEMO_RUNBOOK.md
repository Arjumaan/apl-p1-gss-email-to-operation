# Repeatable demo

Start with `make up`, `make seed`, and the imported, published n8n workflows
(see [n8n setup](../n8n/README.md)). Local LLM or mock mode must be configured.
The current dataset contains ten labelled synthetic messages, not the final
100-message MVP dataset.

## Reset

Wait for n8n executions and any approval/send requests to finish. Do not send
new mail or use the dashboard during reset. Operational rows and every
GreenMail message, including customer inboxes, are permanently deleted.

```sh
make demo-reset                 # warning; exits without changing anything
make demo-reset ARGS=--yes       # explicit confirmation
# Equivalent on a POSIX shell:
sh scripts/reset_demo.sh --yes
```

Requires a running backend, Postgres, n8n and GreenMail. The script pauses n8n
for the purge and always attempts to resume it, including on failure. Run only
on the local synthetic demo, when idle; pausing does not cancel in-flight
executions. If interrupted after the mailbox purge, rerun the confirmed reset.
The mail purge and database transaction cannot form a single atomic transaction.

The reset truncates emails, classifications, jobs, tasks, drafts, followups,
reference_counters and audit_log, restarting their identities. It preserves
departments, mailboxes, users, sla_rules, Alembic history and n8n configuration.
It calls the idempotent seed and records a new demo.reset audit event.
Reset enumerates accounts through GreenMail's internal API, then deletes and
expunges messages from every selectable IMAP folder. This preserves mailbox UIDs
so n8n's saved IMAP checkpoints keep working. Configured users remain intact. Reference sequences restart at 00001.
See the [GreenMail API documentation](https://greenmail-mail-test.github.io/greenmail/#api).

Windows: the Make target uses Git for Windows' sh at
`C:/Program Files/Git/bin/sh.exe`. Override `DEMO_SHELL` if installed elsewhere.
Shell files use LF line endings. Git Bash path conversion is disabled for Docker
commands so container paths remain intact.

## Send samples

```sh
docker compose --env-file infra/.env -f infra/docker-compose.yml exec -T backend \
  python /demo/scripts/send_samples.py --count 10 --delay 2 --batch-size 4
```

Or run locally: `python scripts/send_samples.py --count 10 --delay 2`.
Host defaults are localhost:3025; the container uses SMTP_HOST and SMTP_PORT
from its environment. No SMTP authentication is needed for GreenMail.

Options combine: `--category quotation`, `--only-id sample-001` (or the exact
Message-ID), `--count N`, `--delay seconds`, `--batch-size N`, and
`--mailbox sales@gss.test`. Mailbox overrides the destination for the selected
messages; it is not a filter. Category/ID filtering happens before count.
Batch size is messages per SMTP connection. Delay is between every pair of
emails, also across batches, with no delay before the first or after the last.

The sender validates the whole selection before connecting. It preserves the
file's Message-ID, In-Reply-To and References. When References is absent for a
reply, it uses In-Reply-To. Re-sending the same fixtures intentionally exercises
backend deduplication; use reset before replaying a full demo.
Both flat labels/body and the existing nested classification/body_text format
are supported. Missing mailbox metadata maps quotations to SALES,
documentation to DOCS, and other categories to the OPS intake inbox.

## Inspect the result

n8n's WF1 and WF2 execution views should show successful ingest and processing.
Sign in at http://localhost:5173 with a seeded demo account and open Approvals
for real pending drafts. Boards, Needs Review and Manager now use the live API.
See [dashboard usage and smoke tests](../dashboard/README.md) for task actions,
manual review, approval, and read-only Branch Screen links.

GET http://localhost:8000/drafts?status=pending with a demo JWT shows generated
drafts. Information messages intentionally create no task or draft.
For a complete ten-email check, use Postgres:

```sh
docker compose --env-file infra/.env -f infra/docker-compose.yml exec -T postgres \
  psql -U gss -d gss -c "SELECT e.message_id, m.address, e.status, j.reference_no FROM emails e JOIN mailboxes m ON m.id=e.mailbox_id LEFT JOIN jobs j ON j.id=e.job_id ORDER BY e.id;"
```

Run `make test` for backend, script and dashboard checks. The demo script tests
cover reset refusal, message identity, threading, filters, mailbox overrides,
batch connection limits and delivery delay.

## Verified on 9 December 2026

Confirmed reset completed in 2.99 seconds wall time. All operational rows and
reference counters were empty afterward, and all three configured GreenMail
inboxes were empty. Seed counts remained 7 departments, 3 mailboxes, 6 users,
and 12 SLA rules. The no-confirmation path exited before any Docker operation.

The corrected reset preserves IMAP UIDs. Replaying all ten messages at a
two-second delay produced 10 emails, 9 tasks and 9 pending drafts. The
information message was routed with no task or draft. Sample 010 reused
sample 001's GSS-SALES-2026-00001 reference. No replies were sent.
Authenticated GET /drafts?status=pending returned HTTP 200 and 9 drafts.
make test passed 80 backend tests (1 optional real-model test skipped),
17 script/evaluation tests, and the dashboard build.
