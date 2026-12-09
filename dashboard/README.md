# GSS operations dashboard

React 18, strict TypeScript, Tailwind, TanStack Query and React Router.
All workflow screens use the real backend API. MSW previews have been removed.

Start the stack with `make up`, seed with `make seed`, then open
http://localhost:5173. The seeded accounts and demo password are in the root
README. For host development use `npm ci` and `npm run dev`.
Docker bind mounts use Vite polling so edits are detected on Windows.

## API and session

`make api-types` generates `src/api/schema.d.ts` from backend OpenAPI using
openapi-typescript. The openapi-fetch wrapper attaches the in-memory JWT and
handles 401 by clearing the session and query cache. A reload restores the
session from sessionStorage. Tokens are not written to localStorage.

`VITE_API_URL` defaults to `/api`. Vite proxies this to VITE_API_TARGET
(default http://localhost:8000; Docker uses backend:8000). For a separate API
origin, configure backend CORS. Vite variables are public; never store secrets
in them.

Boards, approvals, email details, review and overview poll every 3 seconds.
Network outages show a connection banner. Empty/error states offer clear
feedback and retry. Writes invalidate cached reads after server confirmation.

## Screens

- /boards: department filter, Open / In progress / Done columns, reference,
  customer, priority, due time, overdue badge, and Start / Done actions.
  Open a task title for the email detail drawer. Follow-up tasks without an
  email support task actions but do not open an email drawer.
- Email drawer: original message, AI category, human correction, urgency,
  confidence, extracted fields, reference, and current draft.
- /approvals: original email and reply side by side, inline editing,
  Approve and Send, Reject, and Retry send for approved drafts. Sent confirmation
  requires the returned or polled draft status to be sent. A 502 explains that
  approval was saved but delivery was not confirmed.
- /needs-review: live queue with manual category selection and pipeline resume.
- /manager: manager/admin-only statistics, overdue task list, response time,
  review count, and per-department SVG bars. Response time averages receipt to
  sent_at for sent replies; no sent replies shows a dash.
- /settings: read-only configuration mockup backed by GET /settings. It displays
  mailboxes, category routing, reference format, clock scale, and SLA rules.
  There are no write controls.
- /branch-screen: standalone display with Urgent / Pending / Completed today,
  high-contrast large text, a fullscreen button, and a 3-second refresh.
  It works without a user session when a valid read-only token is in the URL.

## Manual correction

PATCH /emails/{id}/category keeps the existing contract and also resumes the
pipeline, so the browser never needs an orchestration API key. It records the
human category in corrected_category. AI category and confidence remain visible.
Quotation extraction and reply generation still pass through Pydantic validation.
If AI work still fails, the email remains in Needs Review.

The correction, rerouting, and regeneration share the email row lock and a
transaction. The existing thread reference is retained. Existing tasks are
rerouted without duplication, and a pending/rejected draft is regenerated in
place as pending, clearing edited_body. Information removes an unsent draft and
its task. Approved or sent replies return 409 and are never modified.
If regeneration fails, the obsolete draft is rejected and the email returns
to Needs Review, preventing approval of a stale reply. Unexpected failures
follow the pipeline error handling path.

## Read-only Branch Screen links

Sign in as manager/admin and choose Branch Screen in the sidebar. Pick a
department (or all) and create a 24-hour link. Open that URL on the display;
it needs no dashboard login. The URL itself grants read-only display access,
so share it only with the intended display.

POST /branch-screen/token requires a manager/admin JWT and accepts
`{department?,hours?}` (default 24 hours, maximum 168).
GET /branch-screen?token=... verifies a signed, expiring branch:read token.
It cannot authenticate to any dashboard or write endpoint. Normal user JWTs
are not valid display tokens. Issuance is audited without recording the token.

The feed exposes only task titles, references, departments, priority and times;
it excludes customers, email IDs, bodies and drafts. Department scope is fixed
inside the token. Urgent means active high-priority, escalated, or overdue work.
Completed today uses the server's UTC day. Responses are no-store and use a
no-referrer policy; the page also sets no-referrer. Expired links require a new
link from a manager/admin. Rotating JWT_SECRET invalidates existing display
links as well as normal login sessions.

## Verification

```sh
npm run build
npm run lint
npx playwright install chromium
# Use values for the local synthetic stack, not production credentials:
SMOKE_API_KEY=<local-api-key> SMOKE_PASSWORD=<seeded-demo-password> npm run test:smoke
```

PowerShell: set `$env:SMOKE_API_KEY` and `$env:SMOKE_PASSWORD` before running
`npm run test:smoke`. Optional SMOKE_API_URL and SMOKE_DASHBOARD_URL override
the localhost defaults. Keep the backend in mock mode for deterministic smoke
fixtures and import/publish n8n workflows before the live send test.

The first smoke test creates a unique synthetic quote through the pipeline,
logs in, starts its task, opens the email drawer, edits its draft, approves
the send through the live n8n workflow, checks sent status, and opens Manager
and Settings. It sends one synthetic reply to ui-smoke-customer@gss.test.
The second test injects a client-side 502 and retry response to exercise the
failure UI without sending another reply; its real pending fixture is rejected
afterward. The third opens a real scoped display link in a fresh browser session.

Screenshots go to ignored `artifacts/`; reports and failures are ignored too.
The smoke test deliberately leaves its synthetic records for inspection.
Backend integration tests use a separate disposable Postgres database and cover
manual resumption, no duplicate tasks/drafts, task actions, protected replies,
role restrictions, display-token isolation, expiry and UTC completion grouping.

## Verified on 9 December 2026

The production build and ESLint passed. The three Playwright smoke tests passed
in 13 seconds: live login/task/edit/approve, injected 502/retry, and public
scoped Branch Screen. GreenMail contained the human-edited reply signed
GSS Sales Team. The repository checks passed 88 backend tests (one optional
real-model test skipped), 17 script tests, and the dashboard build. An additional
regression covers failed regeneration invalidating an obsolete pending reply.
