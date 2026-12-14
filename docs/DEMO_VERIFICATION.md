# Demo safety verification — 14 December 2026

Ran against the real local Docker stack with `LLM_MODE=mock`. The backend,
PostgreSQL, n8n IMAP workflows, SMTP and recipient inboxes were real. No
TestClient, dependency override or process-all fallback was used in these runs.

GreenMail was restarted before run 1, deliberately resetting its IMAP UID
counter while n8n retained old checkpoint data. Updated WF1 ignores those stale
checkpoints and uses UNSEEN/mark-read.

## Run 1

Command: `make demo-test ARGS=--yes`

```text
Preflight PASS: backend, n8n, SMTP and IMAP reachable; LLM_MODE=mock
Seed complete: 7 departments, 3 mailboxes, 6 users, 12 SLA rules.
Demo reset complete in 0.80s.
Sent 10 synthetic emails via greenmail:3025.
PASS: 10 ingested, departments={'CUS': 1, 'DOCS': 2, 'EXC': 1, 'FIN': 1, 'OPS': 2, 'SALES': 2}, 9 pending drafts, 0 outgoing replies; pending send blocked
Sent 1 synthetic emails via greenmail:3025.
PASS: edited approval delivered 1 GreenMail reply with reference; repeat approval, retry, callback and 8 concurrent webhook replays produced 0 extra replies
DEMO E2E PASS (mock, 28.85s)
```

## Run 2, immediately afterward

Command: `make demo-test ARGS=--yes`

```text
Preflight PASS: backend, n8n, SMTP and IMAP reachable; LLM_MODE=mock
Seed complete: 7 departments, 3 mailboxes, 6 users, 12 SLA rules.
Demo reset complete in 2.49s.
Sent 10 synthetic emails via greenmail:3025.
PASS: 10 ingested, departments={'CUS': 1, 'DOCS': 2, 'EXC': 1, 'FIN': 1, 'OPS': 2, 'SALES': 2}, 9 pending drafts, 0 outgoing replies; pending send blocked
Sent 1 synthetic emails via greenmail:3025.
PASS: edited approval delivered 1 GreenMail reply with reference; repeat approval, retry, callback and 8 concurrent webhook replays produced 0 extra replies
DEMO E2E PASS (mock, 28.87s)
```

Both commands exited 0. Each independently reset operational rows, counters and
all GreenMail mail before sending. The extra one-email send exercised duplicate
ingest; database counts remained ten emails and nine email-linked tasks/drafts.
Thread reference reuse, edited reply content and reference-bearing subject were
asserted. Exactly one durable delivery claim remained after the replay attempts.

## Other checks

```text
make seed
Seed complete: 7 departments, 3 mailboxes, 6 users, 12 SLA rules.

make test
95 passed, 1 skipped, 48 warnings in 23.95s
30 passed in 3.88s
tsc --noEmit && vite build
2290 modules transformed; built in 5.62s

ruff check app
All checks passed!

make eval LLM_MODE=mock
Emails evaluated 10
Category accuracy 100.00% (10/10)
Needs Review 0.00% (0/10)
Accuracy gate PASS (minimum 85%)
```

The skipped test calls a real model. Warnings were the existing short synthetic
JWT signing key warning and an upstream TestClient deprecation. Real-model
accuracy and protected-tunnel connectivity were not verified in this task.

Backend regression coverage includes twenty concurrent guard calls granting
exactly one send claim, a lost callback retaining the claim, blocked retry after
uncertain delivery, pending/rejected send refusal, connection retry backoff, and
a model timeout reaching Needs Review while the next email processes normally.

One memory snapshot after run 1:

```text
gss-backend-1    80.89MiB / 384MiB
gss-dashboard-1  173.2MiB / 256MiB
gss-n8n-1       410.4MiB / 512MiB
gss-greenmail-1  87.02MiB / 256MiB
gss-postgres-1   73.67MiB / 256MiB
```

Total observed: about 825 MiB; configured limits total 1,664 MiB. The host model
is excluded. This is a point-in-time measurement, not a claim about every peak.

## Failures found and corrected before these consecutive passes

- Stored UID checkpoints skipped all mail after GreenMail restarted. WF1 now
  uses UNSEEN/mark-read with stored UID tracking disabled.
- A correctly skipped duplicate caused n8n to return “No item to return was
  found”. WF6 now connects its no-send branch to a normal guard response.
- Concurrent approved lookups could previously both reach SMTP. A committed
  audit claim under the email lock now grants permission only once. Uncertain
  delivery stays blocked for inspection; SMTP itself is never automatically
  retried. This is at-most-once permission, not an atomic SMTP/database commit.

See [the runbook](DEMO_RUNBOOK.md) for the ten-minute presentation, reset
confirmation, safe recovery and explicit offline fallback.

After the two consecutive passes, the runbook’s ambiguity example was also
verified through actual SMTP/n8n: Needs Review appeared, a manual Operations
correction created an OPS task and pending draft, and no additional reply was
approved or sent. The running stack retains that supplemental synthetic example.
