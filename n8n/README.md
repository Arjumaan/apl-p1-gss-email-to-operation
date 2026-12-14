# GSS n8n workflows

These workflows target the pinned n8n version in Compose. Business rules, approval checks, normalization, and scheduling run in the backend.

| File | Workflow | Nodes |
| --- | --- | --- |
| workflows/wf1_ingest.json | WF1 · Ingest email | Three IMAP triggers, shared mapping request, ingest request, duplicate check, Execute Workflow |
| workflows/wf2_understand.json | WF2 · Understand and route | Execute Workflow companion trigger, four pipeline requests, Needs Review checks |
| workflows/wf6_send_reply.json | WF6 · Send approved reply | Authenticated webhook, approved-draft lookup, send check, SMTP, sent callback |
| workflows/wf7_scheduler.json | WF7 · Follow-ups and escalations | One-minute schedule and scheduler request |
| workflows/wf8_error.json | WF8 · Report workflow errors | Error Trigger and backend error request |

The Execute Workflow companion trigger is included with the user's approval. Shared mapping uses an HTTP Request node. WF2 accepts all incoming data from WF1.

## Import and publish

1. Run `make up` and `make seed`.
2. Keep `API_KEY` consistent between the backend and n8n. Compose loads it from the local environment with the example fallback. GreenMail authentication is disabled for the demo. Optional `GREENMAIL_PASSWORD` is used by imported IMAP credentials. When it is absent, the importer generates a password and stores it in n8n, because the IMAP node requires a nonempty password.
3. From the repository root run `sh n8n/import.sh`. On Windows use Git Bash, for example `& 'C:\Program Files\Git\bin\bash.exe' n8n/import.sh` in PowerShell.
4. Wait for the script to restart n8n and finish its health check. Open http://localhost:5678 and finish local owner setup if the instance still shows the setup screen.
5. Check the published state of WF1, WF2, WF6, WF7, and WF8. Send a synthetic message to `sales@gss.test`, `ops@gss.test`, or `docs@gss.test` through SMTP on localhost:3025. Open WF1's execution and its linked WF2 execution.

The script stops n8n while importing to keep each process within the container memory limit. It imports credentials through the n8n CLI in a temporary container, imports the JSON files, publishes each GSS workflow, and restarts the server even when an import fails. Temporary credential files are private and removed on exit. Existing credential IDs are preserved. Reimport updates the five fixed GSS workflow IDs. Export any manual edits to these workflows before reimporting.

The imported credential names are GreenMail Sales, GreenMail Ops, GreenMail Docs, GreenMail SMTP, and GSS Backend API. Credential values are generated from environment variables and stored by n8n. If you rotate API_KEY, update the GSS Backend API credential in the UI or run the importer with `GSS_REFRESH_CREDENTIALS=1`. That option replaces the five GSS credentials from the current environment.

## Manual recovery in the UI

1. Open http://localhost:5678. Complete owner setup or sign in.
2. In the personal project, open Credentials and select Create credential.
3. Create three IMAP credentials named **GreenMail Sales**, **GreenMail Ops**, and **GreenMail Docs**. Set Host to `greenmail`, Port to `3143`, SSL/TLS off, and User to `sales`, `ops`, or `docs`. Enter the configured GREENMAIL_PASSWORD or any nonempty demo password. With GreenMail authentication disabled, any password is accepted. Save each credential.
4. Create an SMTP credential named **GreenMail SMTP**. Set Host to `greenmail`, Port to `3025`, SSL/TLS off, Disable STARTTLS on, and leave User and Password empty. Save it.
5. Create a Header Auth credential named **GSS Backend API**. Set Name to `X-API-Key` and Value to the backend API_KEY. Save it.
6. Select Create workflow. Open the workflow menu, choose Import from File, and import `wf8_error.json`. Repeat for WF2, WF6, WF7, and WF1.
7. Open every HTTP Request node and select **GSS Backend API**. In WF6, select the same credential in the webhook Header Auth field and select **GreenMail SMTP** in Send approved email. Select each mailbox's corresponding credential in WF1.
8. Open WF1's Process email node. Select WF2 in its workflow picker and enable waiting for completion. WF2's trigger must use Accept all data.
9. Open Settings in WF1, WF2, WF6, and WF7. Select WF8 as the Error Workflow. WF8 has no error workflow assigned.
10. Publish each workflow. On older n8n versions use Activate. Check the node error indicators and credential tests if publication fails.
11. Send a new synthetic email after WF1 is published. Open Executions, select the WF1 run, and open its WF2 sub-execution. Already-read mail may need to be marked unread or sent with a new Message-ID before the trigger picks it up.
12. If publication succeeds but the IMAP triggers fail to connect, confirm GreenMail is running and that the host, port, TLS setting, user, and password match the credential settings above.

## Send and error handling

The authenticated dashboard API `POST /drafts/{id}/approve` dispatches the approved reply automatically. For direct administrative testing, POST to `http://localhost:5678/webhook/send-approved-reply` with the `X-API-Key` header and JSON containing `draft_id`. WF6 asks the backend for the stored approved reply. The backend supplies the actual mailbox address, original sender, subject, and edited body. Pending and rejected drafts are refused. Already-sent drafts stop before SMTP. The sent callback runs after SMTP success.

SMTP delivery and the database callback are separate operations. If SMTP succeeds and Mark reply sent fails, confirm delivery and inspect the draft status before retrying the callback directly. Already-sent drafts return 409 from the callback. The backend records a durable draft.delivery_claimed audit entry before returning SMTP content. Repeated executions receive send=false, even while the draft remains approved. Retry-send refuses uncertain claimed deliveries. Never retry the SMTP node or delete the claim; after proving delivery, retry only the sent callback. Safe pipeline HTTP nodes retry three times with one-second waits; claim and SMTP nodes have no automatic retries.

Backend requests carry the n8n execution ID. Ingest, understand, and approved-send lookup record the email association in audit_log. WF8 logs each failed execution once and marks its linked email as error, preserving completed emails. Activation failures without an execution ID are logged using the workflow ID.

The scheduler escalates overdue tasks using sla_rules and creates due quotation follow-up tasks. Follow-up step 3 is assigned to a SALES manager when one is available. All deadlines honor DEMO_TIME_SCALE.

## Local verification

Verified with the backend in mock mode on 8 December 2026. Sales IMAP ingestion completed as WF1 execution 3 and WF2 execution 4. PostgreSQL recorded email 2, a SALES task, draft 2, and reference `GSS-SALES-2026-00002`, including the synthetic attachment name.

A pending-draft webhook was refused before SMTP (WF6 execution 6). WF8 execution 7 logged that failure in audit_log. After an audited demo approval, WF6 execution 8 delivered the reply to the synthetic customer's GreenMail mailbox and marked the draft sent. The sender was `sales@gss.test`, and the signature was GSS Sales Team. Three quotation follow-ups were scheduled. WF7 executions completed successfully on the one-minute schedule.

Backend verification passed 50 tests with one optional real-model test skipped. The evaluation harness passed 10 tests.

## Restart-safe inbox tracking

WF1 searches UNSEEN, marks processed trigger messages read, and sets
trackLastMessageId=false on all three IMAP nodes. GreenMail mail is ephemeral;
its UIDs can restart below n8n’s saved checkpoints after a container restart.
Unread filtering avoids that skip while backend Message-ID uniqueness prevents
duplicate rows. Import the updated WF1 before rehearsing a restarted stack.

WF6 connects both IF outputs: the no-send branch confirms the stored guard
result and returns a normal webhook response. This avoids an n8n 500 when
a duplicate delivery is correctly skipped. SMTP itself is never retried.
