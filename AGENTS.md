# AGENTS.md - GSS Email-to-Operations MVP
Read this file fully before every task. It is the single source of truth for the stack, contracts and rules.

## 1. What we are building

A demo-grade MVP for Global Shipping Services (GSS), a freight forwarder with 11 branches. It turns incoming emails into tracked work:
email arrives (IMAP) -> classify + extract (local LLM) -> reference number -> route to department -> task created -> AI drafts reply -> human approves/edits/rejects -> reply sent (SMTP) -> follow-ups and escalations
Demo scope (must-haves): classification, reference numbers, departmental routing, task board, AI-drafted replies with approval, overdue escalation, quotation follow-ups, Needs Review queue, branch TV screen, manager overview. Out of scope (mockup only): Zoho CRM sync, BL/document assistance, multi-language, user management UI.

## 2. Hard rules (invariants - never break these)

No email is ever sent unless drafts.status = 'approved'. Enforce in the backend send path and cover it with a test.
Synthetic data only. Never commit real emails, credentials or tokens. Only .env.example is committed.
LLM output is always validated with Pydantic. On invalid JSON, retry once, then set the email to needs_review. Never crash the pipeline.
Pipeline steps are idempotent, keyed by email_id. Re-running a step must not create duplicate jobs, tasks or drafts.
Every state change writes an audit_log row (actor = user id or system/ai).
Small-model friendly. Target model is a ~3B quantised model on 8 GB RAM, CPU only. Keep prompts short, use 3-5 few-shot examples, temperature 0, num_ctx 4096, truncate email bodies to 3000 characters.
Rules before LLM. Regex and header logic run first (reference numbers, thread links, container types). The LLM only handles what rules cannot.
The model is swappable by env var only. No model name hard-coded anywhere outside config.
Memory budget: the whole Docker stack (excluding the model, which runs on the host) must fit in about 2 GB. Set mem_limit on every container.
Do not change API contracts, table names or enum values in this file without being asked. If you must, say so clearly in your final message.

## 3. Stack

Layer
Choice
Orchestration
n8n (self-hosted, Docker), workflows stored as JSON in n8n/workflows/
Backend
Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, httpx, pytest, ruff
Database
Postgres 16
LLM
Ollama on the host (default). Optional llama.cpp server or any OpenAI-compatible endpoint. A mock mode for development.
Frontend
React 18 + Vite + TypeScript (strict) + Tailwind + TanStack Query + react-router
Test mail server
GreenMail (greenmail/standalone) for IMAP, SMTP and POP
Infra
Docker Compose, Makefile
Design decision: n8n is the visible orchestrator (IMAP trigger, step calls, send, scheduler), but all business logic lives in the Python backend as small idempotent HTTP endpoints. n8n workflows stay thin: trigger, HTTP Request nodes, IF, Send Email.

## 4. Repo layout

```text
.
├── AGENTS.md
├── Makefile
├── README.md
├── infra/
│   ├── docker-compose.yml
│   ├── .env.example
│   └── cloudflared/config.example.yml
├── backend/
│   ├── pyproject.toml
│   ├── alembic/
│   └── app/
│       ├── main.py
│       ├── config.py
│       ├── db.py
│       ├── models.py
│       ├── schemas.py
│       ├── auth.py
│       ├── routers/        # auth.py, emails.py, tasks.py, drafts.py, stats.py, pipeline.py, scheduler.py
│       ├── services/       # rules.py, llm/, classify.py, extract.py, reference.py, routing.py, draft.py, sla.py
│       ├── prompts/        # classify.md, extract_quotation.md, draft_reply.md (+ few-shot JSON)
│       └── tests/
├── dashboard/              # React app
├── n8n/
│   ├── workflows/          # wf1_ingest.json ... wf8_error.json
│   └── import.sh
├── data/
│   ├── sample_emails.json  # 100 labelled synthetic emails
│   └── seed.sql
├── scripts/
│   ├── send_samples.py
│   ├── eval.py
│   └── reset_demo.sh
└── docs/
    ├── DEMO_RUNBOOK.md
    └── TUNNEL.md
```

## 5. Environment variables (infra/.env.example)

```dotenv
DATABASE_URL=postgresql+psycopg://gss:gss@postgres:5432/gss
API_KEY=change-me                 # n8n -> backend (header X-API-Key)
JWT_SECRET=change-me
LLM_MODE=ollama                   # ollama | openai_compat | mock
LLM_BASE_URL=http://host.docker.internal:11434
LLM_MODEL=qwen2.5:3b-instruct     # change per machine, never hard-code
LLM_API_KEY=
CF_ACCESS_CLIENT_ID=              # optional, sent as headers when set
CF_ACCESS_CLIENT_SECRET=
CONFIDENCE_THRESHOLD=0.65
DEMO_TIME_SCALE=1                 # 1 = real time. 1440 = one "day" per minute.
N8N_SEND_WEBHOOK_URL=http://n8n:5678/webhook/send-approved-reply
REFERENCE_PREFIX=GSS
SMTP_HOST=greenmail
SMTP_PORT=3025
IMAP_HOST=greenmail
IMAP_PORT=3143
```

## 6. Domain model

Categories (enum, lowercase): quotation, operations, documentation, finance, customs, exception, information
Category -> department code: quotation=SALES, operations=OPS, documentation=DOCS, finance=FIN, customs=CUS, exception=EXC, information=INFO
Urgency: low, normal, high
Email status: new, understood, routed, drafted, needs_review, done, error
Task status: open, in_progress, done
Draft status: pending, approved, rejected, sent
Reference format: GSS-<DEPT>-<YYYY>-<NNNNN>, for example GSS-SALES-2026-00481. Sequence is per department per year. Placeholder format until confirmed onsite, so it must be configurable.
Thread rule: if an email has an in_reply_to/references match, or a reference number found in subject/body, reuse that job's reference. Otherwise create a new job.
Default SLA minutes (due / escalate after overdue):
Category
normal
high
quotation
120 / 30
60 / 15
operations
240 / 60
120 / 30
documentation
240 / 60
90 / 30
finance
480 / 120
240 / 60
customs
240 / 60
120 / 30
exception
60 / 15
30 / 10
information
no task unless needs attention

Quotation follow-ups after a quotation reply is sent: step 1 at +2 days, step 2 at +5 days, step 3 at +10 days (escalation to sales manager). All intervals are divided by DEMO_TIME_SCALE.

## 7. Database schema (create with Alembic, plain SQL shown for clarity)

```sql
create table departments (code text primary key, name text not null);

create table mailboxes (
  id serial primary key, address text unique not null, display_name text,
  imap_host text, imap_port int, smtp_host text, smtp_port int, username text,
  department_hint text references departments(code), active boolean default true);

create table users (
  id serial primary key, name text not null, email text unique not null,
  role text not null check (role in ('staff','manager','admin')),
  department text references departments(code), password_hash text not null);

create table jobs (
  id bigserial primary key, reference_no text unique not null,
  dept_code text references departments(code), type text, customer_name text,
  status text default 'open', created_at timestamptz default now());

create table emails (
  id bigserial primary key, mailbox_id int references mailboxes(id),
  message_id text unique not null, in_reply_to text, references_header text, thread_id text,
  from_addr text, from_name text, to_addrs text, subject text, body_text text,
  has_attachments boolean default false, attachment_names text[],
  received_at timestamptz, job_id bigint references jobs(id),
  status text default 'new' check (status in ('new','understood','routed','drafted','needs_review','done','error')),
  error_detail text, created_at timestamptz default now());

create table classifications (
  id bigserial primary key, email_id bigint unique references emails(id) on delete cascade,
  category text, urgency text, intent text, customer_name text, existing_reference text,
  summary text, confidence numeric, extracted jsonb default '{}', rule_hits jsonb default '{}',
  model text, latency_ms int, corrected_category text, created_at timestamptz default now());

create table reference_counters (
  dept_code text, year int, last_value int default 0, primary key (dept_code, year));

create table tasks (
  id bigserial primary key, job_id bigint references jobs(id), email_id bigint references emails(id),
  department text references departments(code), title text, priority text,
  owner_user_id int references users(id),
  status text default 'open' check (status in ('open','in_progress','done')),
  due_at timestamptz, escalated boolean default false, completed_at timestamptz,
  created_at timestamptz default now(), unique (email_id));

create table drafts (
  id bigserial primary key, email_id bigint unique references emails(id),
  subject text, body text, edited_body text,
  status text default 'pending' check (status in ('pending','approved','rejected','sent')),
  approved_by int references users(id), approved_at timestamptz, sent_at timestamptz,
  created_at timestamptz default now());

create table followups (
  id bigserial primary key, job_id bigint references jobs(id), step int, due_at timestamptz,
  status text default 'scheduled' check (status in ('scheduled','task_created','cancelled')),
  unique (job_id, step));

create table sla_rules (
  category text, priority text, due_minutes int, escalate_after_minutes int,
  primary key (category, priority));

create table audit_log (
  id bigserial primary key, actor text, action text, target_type text, target_id text,
  detail jsonb default '{}', created_at timestamptz default now());
```

## 8. API contracts

Dashboard endpoints use a JWT bearer token. Pipeline and scheduler endpoints use the X-API-Key header. Return JSON. Errors use { "detail": "..." }.
Auth: POST /auth/login {email,password} -> {token,user}
Emails: GET /emails?status=&category=&mailbox_id=&limit= - GET /emails/{id} (with classification, job, task, draft) - PATCH /emails/{id}/category {category} (human correction, writes audit)
Tasks: GET /tasks?department=&status=&overdue= - PATCH /tasks/{id} {status?,owner_user_id?}
Drafts: GET /drafts?status=pending - PATCH /drafts/{id} {edited_body} - POST /drafts/{id}/approve - POST /drafts/{id}/reject
Stats: GET /stats/overview (emails processed, pending, overdue, needs_review count, average response minutes, by-department counts)
Health: GET /health
Pipeline (called by n8n): POST /pipeline/ingest body = parsed email (message_id, mailbox address, from, to, subject, body_text, in_reply_to, references, received_at, attachment_names) -> {email_id, duplicate} POST /pipeline/understand {email_id} -> rules, classify, extract; sets understood or needs_review POST /pipeline/reference {email_id} -> job + reference number (thread-aware) POST /pipeline/route {email_id} -> task with SLA due time; sets routed POST /pipeline/draft {email_id} -> pending draft; sets drafted POST /pipeline/process-all {email_id} -> runs the four steps in order (used by tests and as a fallback) POST /pipeline/mark-sent {draft_id} -> sets sent, schedules quotation follow-ups POST /scheduler/tick -> escalates overdue tasks, creates due follow-up tasks, returns counts
POST /drafts/{id}/approve sets approved, then POSTs {draft_id, to, subject, body} to N8N_SEND_WEBHOOK_URL. If n8n is unreachable the draft stays approved and the API returns 502 with a clear message so the UI can offer Retry.

## 9. n8n workflows

ID
Name
Trigger
Nodes
WF1
Ingest
Email Trigger (IMAP), one per mailbox
HTTP ingest, IF not duplicate, Execute WF2
WF2
Understand
Execute Workflow
HTTP understand, HTTP reference, HTTP route, HTTP draft
WF6
Send approved reply
Webhook send-approved-reply
Send Email (SMTP), HTTP mark-sent
WF7
Scheduler
Schedule every 1 min
HTTP scheduler/tick
WF8
Error handler
Error Trigger
HTTP to log error, set email status error
Only use basic nodes: Email Trigger (IMAP), Webhook, HTTP Request, IF, Schedule Trigger, Send Email, Error Trigger, Execute Workflow. Credentials come from env or n8n credentials, never hard-coded.

## 10. Conventions

Python: type hints everywhere, ruff clean, pytest with the real DB in Docker for integration tests. Keep functions small.
TypeScript: strict mode, no any. Generate API types from the backend OpenAPI schema (openapi-typescript).
Commands that must always work: make up, make down, make seed, make test, make eval, make demo-reset.
Commit after each task with a clear message. Do not leave the repo in a broken state.
Finish every task with: what you built, how to verify it, and anything you could not do.

## 11. Definition of done (MVP)

make up starts the stack from a clean machine in under 3 minutes (excluding model download).
Sending the 100 sample emails produces tasks on the right department boards, with 85 percent or better category accuracy on make eval.
Approve, edit and reject work. The invariant test for rule 1 passes.
Scheduler escalation and quotation follow-ups are visible with DEMO_TIME_SCALE=1440.
docs/DEMO_RUNBOOK.md lets a new person run the full 10-minute demo.

## 12. Local build agents

When the user asks Codex to coordinate a build with OpenCode or Antigravity, open this project in Zed using the computer-use controls available in the current chat. Start an external-agent thread for the requested agent, give it a scoped task, and inspect its response and the shared files. Continue until the requested work is complete.

Both agents are configured globally as custom ACP agents in Zed's user settings at `C:\Users\ARFA Groups\AppData\Roaming\Zed\settings.json`. The launch commands are `opencode.cmd acp` and `agy.exe acp`. Check current tool and filesystem access before choosing UI or terminal control. A new Codex chat needs its own available computer-use or terminal capability. Describe a direct ACP connector as available only when one is present in that chat.
