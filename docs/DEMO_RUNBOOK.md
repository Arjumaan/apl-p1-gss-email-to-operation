# GSS ten-minute demo

Use only synthetic mail. Run commands from the repository root in a POSIX shell
(Git Bash on Windows). Dashboard: <http://localhost:5173>; n8n:
<http://localhost:5678>. Sign in as `admin@gss.test` / `GssDemo123!`.

## Pre-demo checklist

- Docker runs, images are cached, and `make up` / `make seed` pass.
- Ignored `infra/.env` has the intended LLM_MODE/endpoint and
  `DEMO_TIME_SCALE=1440`. Recreate the backend after changes with `make up`.
- All five n8n workflows are published; three IMAP credentials and SMTP connect
  to GreenMail. Import after changes with `sh n8n/import.sh`. Create the n8n
  owner account on first launch.
- Real model: warm with `sh scripts/check_llm.sh --local --mode ollama`, or
  `sh scripts/check_llm.sh` for the configured protected endpoint. Run
  `make eval`; both checks must pass. Keep the host model loaded.
- Both reset rehearsals below pass. Then reset once more while idle:
  `make demo-reset ARGS=--yes`. Never reset during a workflow or approval.
- Login works. Pre-open Boards, Approvals, Manager and n8n Executions.
  Create a read-only Branch Screen link from the sidebar; open it separately.
  The default link expires after 24 hours.
- Only GreenMail receives/sends demo mail. No external mail system is connected.

Define helpers once; these do not print private API keys:

```sh
dc() { docker compose --env-file infra/.env -f infra/docker-compose.yml "$@"; }
send() { dc exec -T backend python /demo/scripts/send_samples.py "$@"; }
tick() { dc exec -T backend python -c 'import httpx; from app.config import settings; r=httpx.post("http://localhost:8000/scheduler/tick",headers={"X-API-Key":settings.api_key},timeout=10); r.raise_for_status(); print(r.json())'; }
dc ps
curl --fail http://localhost:8000/health
dc exec -T backend python /demo/scripts/demo_e2e.py --preflight
```

Preflight checks backend, n8n readiness and IMAP. The rehearsal additionally
proves SMTP, ingestion, routing and actual reply delivery.

## Repeatable release rehearsal

`--yes` authorizes deleting operational rows and **all GreenMail messages**,
including synthetic customer inboxes. Seed tables, n8n owner/configuration and
credentials remain. Reset uses IMAP delete/expunge to preserve mailbox identity and UIDs.
WF1 uses UNSEEN/mark-read with stored UID tracking disabled: GreenMail
can restart with lower UIDs without n8n skipping new mail.

```sh
make demo-test ARGS=--yes
make demo-test ARGS=--yes
make demo-reset ARGS=--yes
```

Each run resets and sends ten diverse fixtures through SMTP and n8n IMAP triggers.
It waits up to three minutes in mock mode (15 for a real model), checks 9 tasks
in their expected departments, 9 pending drafts and zero outgoing replies.
Sample 010 must reuse sample 001's job reference. A resent fixture exercises
ingest deduplication. The test edits/approves one draft, checks its actual
GreenMail recipient/body/reference, repeats approval, tries forbidden sent/retry
paths, and replays the real send webhook eight times concurrently. Exactly one
recipient reply and one durable send claim must remain. Failure exits nonzero.

The controller is `scripts/demo_test.sh`; `scripts/demo_e2e.py` is its container
worker. Neither substitutes process-all for n8n. A real-model accuracy or review
failure is a failed rehearsal; select mock fallback explicitly if needed.

## Presentation: minute by minute

| Time | Action and narration |
| --- | --- |
| 0:00–1:00 | Problem: eleven branches share email work; ownership and promises get lost. Show empty Boards/Approvals. Explain rules, references, routing and human approval. |
| 1:00–2:30 | Live quotation: `send --only-id sample-001`. Open its SALES card/drawer. Show Chennai–Singapore, two 40HC containers, confidence, extracted fields and reference. Click Start. |
| 2:30–3:30 | BL amendment: `send --only-id sample-003`. Filter DOCS; show urgent consignee correction, priority and due time. Actual BL document generation is out of scope; this MVP routes work and drafts replies. |
| 3:30–4:30 | Approval: edit the quotation acknowledgement, Save, then Approve and Send once. Show sent confirmation and receipt using the inbox command below. No price/date promise; GSS Sales Team signature. Leave DOCS pending to demonstrate the barrier. |
| 4:30–5:30 | Branch Screen: open the prepared link full-screen. Show Urgent/Pending/Completed today and three-second refresh. Mark a task Done on Boards and watch it move. Explain the read-only token; no mailbox content or approval controls. |
| 5:30–6:30 | Manager: show processed/pending/overdue/review counts, department bars and average response time based on actual sent replies. |
| 6:30–8:00 | Demo clock: `DEMO_TIME_SCALE=1440` makes one day one minute. Run `tick` or wait for n8n's minute tick. Normal quotation due time is 5 seconds plus 1.25 seconds grace. Step-1 follow-up is due two minutes after approval, step 2 at five and step 3 at ten. Show step 1; do not claim later steps elapsed. |
| 8:00–9:00 | Needs Review: in mock mode run `dc exec -T backend python /demo/scripts/send_review.py`. The ambiguous request has confidence 0.35. Choose Operations manually; show its OPS task and pending draft. A real model may classify it confidently: use an actual rehearsal abstention or explicitly present the mock fallback. |
| 9:00–10:00 | Thread: `send --only-id sample-010`. Its OPS task retains the first quotation's SALES reference through In-Reply-To. This newer customer reply cancels outstanding follow-ups. Close on n8n WF1/WF2/WF6/WF7 and the audit trail. |

Allow inference time with a real model. Do not repeatedly click Approve.
Send sample 010 after demonstrating the follow-up, since it cancels that chain.
At scale 1440, cards can already be overdue on first display; explain the clock.

Check actual receipt without printing credentials or marking messages read:

```sh
dc exec -T backend python -c 'from imaplib import IMAP4; from email import message_from_bytes; c=IMAP4("greenmail",3143); c.login("customer001@gss.test","unused"); c.select("INBOX",readonly=True); ids=c.search(None,"ALL")[1][0].split(); print("Replies:",len(ids)); [print(message_from_bytes(c.fetch(i,"(BODY.PEEK[])")[1][0][1])["Subject"]) for i in ids]; c.logout()'
```

For ten emails at once instead of the timed sequence:

```sh
send --count 10 --delay 2 --batch-size 4
dc exec -T postgres psql -U gss -d gss -c "SELECT e.message_id,e.status,j.reference_no,t.department,d.status AS draft_status FROM emails e LEFT JOIN jobs j ON j.id=e.job_id LEFT JOIN tasks t ON t.email_id=e.id LEFT JOIN drafts d ON d.email_id=e.id ORDER BY e.id;"
docker stats --no-stream
```

## Offline fallback

Before disconnecting, cache images/builds with `make up`, import n8n, and create
its owner account. A fresh machine needs network for initial downloads. Once
cached, the whole demo runs locally without Ollama, Cloudflare or external mail.

1. Edit only `LLM_MODE=mock` and `DEMO_TIME_SCALE=1440` in ignored `infra/.env`.
   Keep other credentials private; mock mode does not use them.
2. Recreate without downloads: `dc up -d --no-build --pull never --wait backend`.
3. Run `make eval LLM_MODE=mock`, then `make demo-test ARGS=--yes`.
4. Reset with `make demo-reset ARGS=--yes` and present the sequence above.
   Explain that classification/drafting use fixtures/keywords; ingestion,
   database, routing, approval, SMTP and scheduler remain real.

To restore a real model, change environment settings, warm it, pass make eval,
recreate the backend and repeat the rehearsal. See [TUNNEL.md](TUNNEL.md).

## Recovery without duplicate sends

- n8n cannot connect: backend attempts three connections with 250/500 ms backoff
  and 10-second timeout per attempt, then returns 502 while retaining approval.
  Restore n8n and use Retry. Safe pipeline HTTP nodes retry three times with
  one-second waits; persisted steps prevent duplicate jobs/tasks/drafts.
- Model transient connect/429/502/503/504 failures back off inside a shared
  60-second request budget. A read timeout immediately becomes Needs Review
  without a second minute-long inference attempt. Correct manually or explicitly
  switch to mock; other emails can continue.
- WF6's send guard permanently records `draft.delivery_claimed` before returning
  SMTP content. Subsequent guards return send=false; retry-send returns 409
  while an uncertain claimed draft remains approved. **Never retry the SMTP
  node or delete its claim.**
- If SMTP succeeded but the callback failed, prove delivery in GreenMail/n8n
  first. Then retry only the callback, substituting the actual draft ID:

  ```sh
  dc exec -T backend python -c 'import httpx; from app.config import settings; r=httpx.post("http://localhost:8000/pipeline/mark-sent",json={"draft_id":1},headers={"X-API-Key":settings.api_key},timeout=10); print(r.status_code,r.text)'
  ```

  Sent drafts return 409. If delivery cannot be proven, retain the claim and
  inspect manually. SMTP and Postgres cannot commit atomically; preventing
  duplicates takes precedence over automatic recovery of uncertain delivery.
- Use the supported IMAP reset rather than GreenMail REST purge. After a
  restart, confirm the current WF1 is imported: UNSEEN/mark-read with
  trackLastMessageId=false avoids stale UID checkpoints.
- Inspect `dc logs --tail 100 backend n8n greenmail` and n8n Executions.
  Never paste private environment files or tokens into reports.

Schema/table/enumeration contracts are unchanged. Claims use the existing audit
log and row locks. Synthetic data only.
