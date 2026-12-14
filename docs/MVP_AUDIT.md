# GSS MVP audit — 14 December 2026

This report covers the requested eleven checks. The dataset was copied byte for
byte from the supplied JSON: 100 synthetic emails, 8 replies and 4 expected
Needs Review cases. SHA256:
`d19193fddbebdbbaaa570910431bacb868aebc8f53486cb6e5008d288ee99a4e`.

The supplied readiness document informed the audit criteria. Its generator,
prompt tuning, model swaps, video recording and network-disconnection suggestions
were not additional commands and were not performed. No product feature,
business table, enum or endpoint was added.

Real-model review routing is not demo-ready: only 0/4 vague
fixtures abstained (readiness target: at least 3/4). Overall accuracy is reported
separately below. The offline business-flow checks passed.

## Results

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Volume-clean startup | PASS | Healthy in 92.35 s; seed succeeded; five services used 889.1 MiB in the initial snapshot. |
| 2 | Schema and API contracts | PASS after fix | No business schema mismatch; all 20 specified endpoints present. Validation error shape corrected. |
| 3 | Evaluation | FAIL | Both full 100-email runs completed. See actual accuracy/recall/field/latency figures below; the real field aggregate predates the narrow reefer fix. |
| 4 | 100-email end to end | PASS, mock mode | 91 drafted, 5 routed, 4 needs_review; 91 pending drafts; 0 errors and 0 unexplained missing tasks. |
| 5 | Threads | PASS after additional fix | All supplied 8/8 share parent job/reference. Extra multiple-reference regression failed before the fix. |
| 6 | Duplicates | PASS | Five duplicate ingests plus all five email processing calls twice: counts stayed 100/88/91/91. |
| 7 | Approval invariant | PASS | Pending/rejected attempts sent zero replies; one JWT-approved quotation delivered one reply with its reference. |
| 8 | Accelerated scheduler | PASS | Scale 1440; 91 original tasks had escalated; 180-second observation created one step-1 follow-up. |
| 9 | Ollama outage/recovery | PASS | Actual server stopped, three SMTP probes tested; fresh post-restart processing checked below. |
| 10 | n8n | PARTIAL | All five published/active; inspected latest 100 executions, failures listed below. |
| 11 | Dashboard | PASS for exercised screens | Build/lint passed; all seven P10 views including the email drawer rendered against the live API. |

“PASS, mock mode” establishes SMTP/n8n/database/business flow, not real-model
accuracy or throughput. The full real evaluation does not touch PostgreSQL.
The outage/recovery probe separately exercises real-model orchestration.
This was a volume-clean start, not an empty image cache or a fresh host install.

## 1. Clean startup and memory

Commands run: `make down`, scoped Compose `down --volumes --remove-orphans`,
`make up`, `make seed`, and `docker stats --no-stream`.

```text
Volume gss_n8ndata Removed
Volume gss_pgdata Removed
MAKE_UP_EXIT=0 TIME_TO_HEALTHY_SECONDS=92.3491184
Seed complete: 7 departments, 3 mailboxes, 6 users, 12 SLA rules.
gss-dashboard-1 221.8MiB / 256MiB
gss-backend-1 90.17MiB / 384MiB
gss-postgres-1 40.58MiB / 256MiB
gss-n8n-1 458MiB / 512MiB
gss-greenmail-1 78.55MiB / 256MiB
```

Observed total: 889.1 MiB; configured default limits total 1,664 MiB. The host
model is excluded. This is a snapshot, not a peak-memory guarantee.
The host has an Intel i3-1215U, 6 cores/8 logical processors, and approximately
8 GB RAM. The Ollama run is CPU-only, using `qwen2.5:3b-instruct`.
Full logs: [startup](audit/2026-12-14/clean-start.txt),
[memory](audit/2026-12-14/memory.txt), [hardware](audit/2026-12-14/hardware.txt).

After volume removal, workflows/credentials required the documented extra
`sh n8n/import.sh` step. It imported five credentials and published all five
workflows. The deleted n8n owner account must be set up again to use its UI;
no new owner credential was created by this audit.

## 2. Contracts: every observed difference

The audit recreated section 7 in a temporary transactional schema, compared
columns/types/nullability/defaults, PKs, unique/check/FK constraints, then rolled
it back. No application schema was changed.

```text
MISSING_TABLES []
SCHEMA_MISMATCHES []
MISSING_ENDPOINTS []
INVALID_LOGIN 422 {"detail":"body.email: Field required; body.password: Field required"}
```

All 12 business tables match. The only extra table is Alembic's
`alembic_version`. Categories/urgency and status checks use the documented
values; SQL uses TEXT/CHECK as specified, not native PostgreSQL ENUM types.

Seven unlisted business/support routes exist: GET /branch-screen, GET /settings,
POST /branch-screen/token, POST /drafts/{id}/retry-send, POST /pipeline/error,
POST /pipeline/map-email, POST /pipeline/send-approved. These are previously
authorized extensions, not missing or renamed section-8 routes. Framework docs,
redoc and OpenAPI endpoints also exist.

Before the fix, malformed requests returned a list under detail, contrary to
the stated string error contract. The handler and generated API types now
describe a string. The multiple-reference reuse defect was an additional behavioral contract
deviation, fixed and detailed in check 5. No table, enum or required endpoint
name was changed. [Before](audit/2026-12-14/contracts.txt),
[after](audit/2026-12-14/contracts-fixed.txt), [enum/check values](audit/2026-12-14/enums.txt),
[auth/query probes](audit/2026-12-14/api-behavior.txt), [OpenAPI](audit/2026-12-14/openapi.json).

## 3. Evaluation: 100 emails in each mode

Actual commands used the unchanged `make eval LLM_MODE=mock` and
`make eval LLM_MODE=ollama` targets, with audit-only PYTHONPATH instrumentation
to retain per-email classification/confidence. Tracing did not alter the
classification or extraction decisions. Latency includes a cold first request
and concurrent audit load; it is not an isolated performance benchmark.

| Metric | Mock, final code | Ollama, full baseline run |
| --- | --- | --- |
| Category accuracy | 96.00% (96/100) | 82.00% (82/100) |
| Needs Review share | 4.00% (4/100) | 0.00% (0/100) |
| Average classify + quotation extraction | 35.16 ms | 22809.31 ms |
| P95 classify + quotation extraction | 62.90 ms | 33518.38 ms |

| Category | Mock recall | Ollama recall |
| --- | ---: | ---: |
| quotation | 93.33% | 93.33% |
| operations | 90.00% | 100.00% |
| documentation | 100.00% | 85.00% |
| finance | 100.00% | 70.00% |
| customs | 100.00% | 87.50% |
| exception | 100.00% | 0.00% |
| information | 100.00% | 60.00% |

| Field | Mock accuracy | Ollama accuracy (baseline) |
| --- | ---: | ---: |
| origin | 93.33% | 70.00% |
| destination | 93.33% | 80.00% |
| container_type | 93.33% | 46.67% |
| quantity | 93.33% | 80.00% |
| cargo | 93.33% | 80.00% |

The mock's four category “errors” are the four deliberately expected
abstentions (S025/S040 quotation, S046/S066 operations), each with synthetic
confidence 0.35. There are no incorrectly accepted mock categories. Missing
extraction on the two review quotations counts as incorrect for all five fields,
including labelled nulls. On the 28 accepted quotations, final mock field
accuracy is 100%.

Real-model treatment of the four vague cases:

```json
[
  {
    "id": "S025",
    "category": "quotation",
    "confidence": 0.95
  },
  {
    "id": "S040",
    "category": "quotation",
    "confidence": 0.95
  },
  {
    "id": "S046",
    "category": "operations",
    "confidence": 0.95
  },
  {
    "id": "S066",
    "category": "operations",
    "confidence": 0.95
  }
]
```

The full real run was already in flight when the generic-reefer overwrite bug
was corrected. Its field aggregate is therefore explicitly a pre-fix baseline;
a complete post-fix real field evaluation was not repeated. Classification
code/prompts/model were not tuned or changed during the audit. The final mock
run and regression test prove preservation of specific 40RH output, not real
model accuracy.

The Ollama command exited through the accuracy gate with MAKE_EVAL_EXIT=2
(GNU Make wrapping script exit 1); no model transport/JSON processing errors
were reported in this 100-email run.

Ten highest-confidence real category errors (ties by email ID):

| Email ID | Expected | Predicted | Model confidence |
| --- | --- | --- | ---: |
| S003 | finance | customs | 0.95 |
| S004 | exception | operations | 0.95 |
| S008 | documentation | customs | 0.95 |
| S017 | finance | information | 0.95 |
| S021 | information | operations | 0.95 |
| S026 | exception | operations | 0.95 |
| S029 | documentation | customs | 0.95 |
| S034 | exception | operations | 0.95 |
| S045 | customs | operations | 0.95 |
| S049 | exception | customs | 0.95 |

Mock category errors under the harness definition (all are intended abstentions):

| Email ID | Expected category | Predicted | Synthetic confidence |
| --- | --- | --- | ---: |
| S025 | quotation | needs_review | 0.35 |
| S040 | quotation | needs_review | 0.35 |
| S046 | operations | needs_review | 0.35 |
| S066 | operations | needs_review | 0.35 |

There are only four mock abstentions; ten mock misclassifications
cannot honestly be supplied. Initial mock evaluation misleadingly reported
100% category accuracy/0% review and 90% container accuracy. Fixing fixture
identity, expected-review handling and the reefer overwrite produced the final
mock figures above.

[Mock output](audit/2026-12-14/eval-mock.md),
[Ollama output](audit/2026-12-14/eval-ollama.md),
[per-email real results](audit/2026-12-14/predictions-ollama-complete.json).

## 4. End to end and missing tasks

Commands: `make demo-reset ARGS=--yes`, then
`python /demo/scripts/send_samples.py --delay 1` in the backend container.
The sender submitted all 100 fixtures through GreenMail SMTP. The audit waited
for terminal processing states and captured counts before security probes.

```text
Sent 100 synthetic emails via greenmail:3025.
EMAIL_STATUSES [{"status": "drafted", "n": 91}, {"status": "needs_review", "n": 4}, {"status": "routed", "n": 5}]
TASKS_PER_DEPARTMENT [{"department": "CUS", "n": 8}, {"department": "DOCS", "n": 20}, {"department": "EXC", "n": 7}, {"department": "FIN", "n": 10}, {"department": "OPS", "n": 18}, {"department": "SALES", "n": 28}]
DRAFT_STATUSES [{"status":"pending","n":91}]
COUNTS {"emails":100,"jobs":88,"tasks":91,"drafts":91}
ERROR_EMAILS []
UNEXPLAINED_MISSING_TASKS []
```

Zero-count email statuses in that snapshot were new, understood, done and error.
INFO has zero tasks. Four category-labelled emails have no task because they
correctly stopped at expected Needs Review: S025, S040, S046, S066. No other
task-requiring classification lacks a task.
[Full queue output](audit/2026-12-14/snapshot.txt),
[send log](audit/2026-12-14/send-100.txt).

The sender does not transmit attachments merely because attachment_names are
present in JSON: 12 fixtures declare names, but the received emails have zero
actual attachments. File contents were not supplied; no attachment contents
were invented during this audit.

## 5. Threads

| Reply | Parent Message-ID | Reply / parent job | Shared reference | Result |
| --- | --- | --- | --- | --- |
| S034 | <sample-022@kaveriauto.example> | 20 / 20 | GSS-OPS-2026-00004 | PASS |
| S055 | <sample-052@kaveriauto.example> | 47 / 47 | GSS-SALES-2026-00009 | PASS |
| S061 | <sample-054@orionpharma.example> | 48 / 48 | GSS-SALES-2026-00010 | PASS |
| S064 | <sample-043@alnoortrading.example> | 32 / 32 | GSS-SALES-2026-00005 | PASS |
| S070 | <sample-056@srivel-textiles.example> | 54 / 54 | GSS-OPS-2026-00012 | PASS |
| S081 | <sample-069@abcexports.example> | 62 / 62 | GSS-DOCS-2026-00014 | PASS |
| S097 | <sample-084@atlas-eng.example> | 76 / 76 | GSS-DOCS-2026-00018 | PASS |
| S098 | <sample-073@atlas-eng.example> | 61 / 61 | GSS-SALES-2026-00014 | PASS |

No supplied-thread failure. An additional reference-only reply test exposed
a real bug: an unknown external reference before the valid allocated reference
created job 2 instead of reusing job 1. Lookup now continues to the next
reference before allocating a new job. Regression evidence:
[pre-fix failure](audit/2026-12-14/multiple-references-baseline.txt) and
[final tests](audit/2026-12-14/tests-final.txt).

## 6. Duplicate processing

Re-ingested S001–S005 and called understand/reference/route/draft/process-all
twice for each. All fifty processing responses were HTTP 200.

```text
DUPLICATE_COUNTS {"before": {"emails": 100, "jobs": 88, "tasks": 91, "drafts": 91}, "after": {"emails": 100, "jobs": 88, "tasks": 91, "drafts": 91}, "unchanged": true}
```

[Every request and response code](audit/2026-12-14/duplicates.txt).

## 7. Approval invariant

Pending and rejected drafts were tried through retry-send, send-approved,
mark-sent, an attempted status PATCH, unauthenticated approve, and the n8n
webhook carrying forged content. Rejected approve with a valid JWT also failed.

```text
retry-send / send-approved / mark-sent: 409
status PATCH: 422
approve without JWT: 401
approve rejected with JWT: 409
n8n unapproved webhook: 500, "Error in workflow"
UNAPPROVED_REPLIES {"before":0,"after":0}
APPROVED_DELIVERY {"id": "S005", "draft_id": 2, "status": "sent", "recipient": "daniel.wong@pacificrim-sourcing.example", "replies": 1, "subject": "Re: Rate request Visakhapatnam to Rotterdam [GSS-SALES-2026-00001]", "reference": "GSS-SALES-2026-00001", "approved_at": "2026-12-14T01:40:06.731245Z"}
```

The webhook 500 is the wrapper around the backend's approval refusal, not a
delivered email. The normal approved request returned sent, and the recipient
inbox contained one actual reply. All tested send entrances respected approval.
[Full responses](audit/2026-12-14/approval.txt).

WF8 deliberately marked the rejected probe's email error after its forbidden
webhook call. The pending probe was subsequently approved/delivered and became
done. Those injected failures occurred after the zero-error 100-email snapshot;
they must not be confused with ingestion failures.

## 8. Scheduler: actual three-minute observation

DEMO_TIME_SCALE was set to 1440 before creating the 100-email tasks; changing
the value later does not retroactively recompute existing due_at values.
No clock mocking, due-time SQL edits or manual scheduler ticks were used.

```text
SCHEDULER_BEFORE escalated_tasks=91 followup_tasks=0
SCHEDULER_WAIT elapsed_seconds=180
SCHEDULER_AFTER escalated_tasks=91 followup_tasks=1
SCHEDULER_DELTA escalated_tasks=0 followup_tasks=1
```

All 91 original tasks had escalated during ingestion. Step 1 for the approved
quotation changed scheduled -> task_created during the wait. Steps 2/3 were
still scheduled at that snapshot. [Timed evidence](audit/2026-12-14/scheduler.txt).

## 9. Actual model outage and recovery

The complete evaluation finished before the Ollama server was stopped, so its
scores were not contaminated by the deliberate outage. The backend was switched
to ollama for this test. The owning server process tree was stopped, three new
synthetic emails were sent through SMTP, then the same model server restarted
and a fresh recovery email was processed.

```json
{
  "outage": {
    "detail": {
      "kind": "outage",
      "llm_mode": "ollama",
      "observed_wait_seconds": 0.05,
      "rows": [
        {
          "message_id": "<audit-outage-3@gss.test>",
          "status": "needs_review",
          "error_detail": null,
          "category": null,
          "confidence": null,
          "model": "qwen2.5:3b-instruct",
          "latency_ms": 852,
          "task_id": null,
          "draft_status": null
        },
        {
          "message_id": "<audit-outage-2@gss.test>",
          "status": "needs_review",
          "error_detail": null,
          "category": null,
          "confidence": null,
          "model": "qwen2.5:3b-instruct",
          "latency_ms": 860,
          "task_id": null,
          "draft_status": null
        },
        {
          "message_id": "<audit-outage-1@gss.test>",
          "status": "needs_review",
          "error_detail": null,
          "category": null,
          "confidence": null,
          "model": "qwen2.5:3b-instruct",
          "latency_ms": 880,
          "task_id": null,
          "draft_status": null
        }
      ]
    },
    "pass": true
  },
  "recovery": {
    "detail": {
      "kind": "recovery-repeat",
      "llm_mode": "ollama",
      "observed_wait_seconds": 44.21,
      "rows": [
        {
          "message_id": "<audit-recovery-repeat-1@gss.test>",
          "status": "drafted",
          "error_detail": null,
          "category": "quotation",
          "confidence": "0.95",
          "model": "qwen2.5:3b-instruct",
          "latency_ms": 26191,
          "task_id": 96,
          "draft_status": "pending"
        }
      ]
    },
    "pass": true
  }
}
```

An initial observer incorrectly treated routed as terminal, then its cleanup
restarted the backend during draft generation. That audit-harness failure is
retained in the log. The observer was corrected and a fresh recovery-repeat
email was used for the final result; the earlier failed observation is not
represented as a successful draft.

The three outage records remain for review; restart does not automatically
reclassify existing idempotent Needs Review records. The recovery check tests a
fresh email. [Commands/results](audit/2026-12-14/failure.txt).
Five extra audit emails remain in the live database (three outage probes, the
initial recovery observer case, and the successful fresh repeat). Counts in check
4 are the preserved 100-email snapshot before these probes, not a claim about
the later mixed audit state. See [final runtime state](audit/2026-12-14/final-state.txt).

Runtime mode was restored to mock afterward; the requested demo scale remains
1440. No private environment values are included here.

## 10. n8n: latest 100 execution window

All five workflow IDs are active: gssWf1Ingest, gssWf2Understand,
gssWf6SendReply, gssWf7Scheduler and gssWf8Error.

```text
recent_count=100
statuses={"success": 94, "error": 6}
```

Every failed execution/node in that final window:

| Execution | Workflow | Failed node | Message |
| --- | --- | --- | --- |
| 106 | gssWf2Understand | Draft reply | The service refused the connection - perhaps it is offline |
| 105 | gssWf1Ingest | Process email | The service refused the connection - perhaps it is offline |
| 91 | gssWf8Error | Log workflow failure | The service refused the connection - perhaps it is offline |
| 90 | gssWf7Scheduler | Run scheduler | The service refused the connection - perhaps it is offline |
| 69 | gssWf6SendReply | Load approved reply | Your request is invalid or could not be processed by the service |
| 67 | gssWf6SendReply | Load approved reply | Your request is invalid or could not be processed by the service |

The two rejected send attempts are expected invariant probes. The first recovery
observer’s cleanup caused the Draft reply / Process email failures. Planned
backend restarts caused scheduler and Log workflow failure connection refusals.
The error-handler failure is a real observability gap during backend downtime,
so this check is PARTIAL even though all workflows are active. Earlier
snapshots retain additional maintenance failures; do not interpret those as unexplained customer-email failures.
[Final window](audit/2026-12-14/n8n-final.json),
[earlier full snapshot](audit/2026-12-14/n8n-executions.txt).

## 11. Dashboard

```text
npm run build -> tsc --noEmit && vite build -> success
npm run lint -> eslint src -> exit 0
BROWSER_PAGE_ERRORS []
EMAIL_DRAWER_PASS
```

Boards, email detail drawer, Approvals, Needs Review, public token-only Branch
Screen, Manager and read-only Settings were present and rendered with real API
data. No missing/broken screen was observed in these checks. This was not an
exhaustive interaction/accessibility or multi-browser test. The sent drawer
correctly omits category correction; a pending drawer showed the selector,
classification, confidence, extracted fields, reference and draft.

[Build](audit/2026-12-14/dashboard-build.txt),
[lint](audit/2026-12-14/dashboard-lint.txt),
[route output](audit/2026-12-14/dashboard-screens.txt),
[drawer output](audit/2026-12-14/dashboard-drawer.txt).
Screenshots are in the same evidence directory.

## Every change made

1. Replaced data/sample_emails.json with the exact supplied 100-email file.
2. Fixed MockClient identity lookup to accept fixture ID or Message-ID before
   subject fallback; honoured expected_needs_review with explicit low synthetic confidence.
3. Fixed generic reefer rule output overwriting validated specific 40RH.
4. Fixed reference lookup stopping at an unknown first reference.
5. Fixed request-validation error responses to use the documented string detail;
   regenerated dashboard OpenAPI types.
6. Preserved the old ten-email unit fixtures under tests/fixtures and pointed
   the tests to that controlled fixture; isolated their normal demo clock so
   DEMO_TIME_SCALE=1440 no longer breaks unrelated SLA assertions.
7. Added focused regression coverage for identity/review, specific reefer,
   multiple-reference reuse and validation-error shape.
8. Added this report and audit-only scripts, outputs and screenshots.
9. Runtime only: removed the two project volumes as requested, recreated/seeded
   services, imported/published workflows, set demo scale, started/stopped/
   restarted the existing local model, and temporarily selected ollama for
   outage testing. Credentials were kept private. No generator/model/prompt
   tuning or application refactor was performed.

Verification after the focused fixes:

```text
make test
98 passed, 1 skipped, 48 warnings in 59.12s
31 passed in 6.33s
tsc --noEmit && vite build: built in 19.26s
```

## Prioritised top ten fixes

| Priority | Fix | Status / evidence |
| --- | --- | --- |
| 1 | Address missed or confidently wrong real-model decisions before a live AI demo; use the error table and per-category recall, not overall accuracy alone. | Pending; no prompt/model tuning was authorized by this audit. |
| 2 | Make vague real emails reliably abstain; confidence near 0.95 is not evidence of certainty. | Pending; expected-review cases above show the gap. |
| 3 | Reduce/plan for CPU latency and measure arrival-to-task with the real model on the intended host. | Pending; eval latency excludes drafting and is not the full screen latency. |
| 4 | Repair the ten-minute runbook and legacy demo-test fixture assumptions for the new 100-email IDs/layout. | Pending; old --only-id sample-001 exits with no matching samples. |
| 5 | Make error reporting survive planned backend downtime, or pause triggers during maintenance. | Pending; Log workflow failure itself failed while the backend was unavailable. |
| 6 | Reuse a valid later reference when an old unknown reference appears first. | Fixed; failing regression before the patch, final tests after it. |
| 7 | Preserve specific reefer codes instead of replacing them with generic rule output. | Fixed; final mock fields 28/30 and accepted quotations 28/28. |
| 8 | Use stable mock IDs and expected review labels, not ambiguous subject fallback. | Fixed; before/after evaluation retained. |
| 9 | Match the published error envelope and generated API types. | Fixed; before list detail, after string detail. |
| 10 | Decouple unit fixtures and SLA tests from the changing demo corpus/clock. | Fixed; original collection failures and scale-dependent failures retained in audit logs. |

Real-model evaluation should be repeated after future model/prompt/rule changes.
The full real extraction aggregate in this report is a baseline, not a claimed
post-fix release gate. The retained logs are the evidence; mock scores are not
presented as proof of model intelligence.

Changed application/test files: backend/app/main.py;
backend/app/services/llm/mock.py; backend/app/services/extract.py;
backend/app/services/pipeline.py; backend/app/tests/conftest.py;
backend/app/tests/test_ai.py; backend/app/tests/test_health.py;
backend/app/tests/test_pipeline.py; backend/app/tests/fixtures/legacy_samples.json;
scripts/test_eval.py; dashboard/src/api/schema.d.ts; data/sample_emails.json.
Generated files: eval_report.md, this report, and the audit-only helpers/outputs/
screenshots listed in [the evidence manifest](audit/2026-12-14/manifest.txt).
