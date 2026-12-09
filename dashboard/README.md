# GSS dashboard

React 18, strict TypeScript, Vite, Tailwind, TanStack Query and React Router.
Run the stack with `make up` and `make seed`, then open http://localhost:5173.
The demo password and seeded accounts are documented in the root README.
For host development: `npm ci`, `npm run dev` (backend on port 8000).
Verify with `npm run build` and `npm run lint`.

## Typed API

Run `make api-types` after starting the backend and rebuilding the dashboard
image when dependencies change. The target generates `src/api/schema.d.ts`
directly from the running backend OpenAPI using openapi-typescript.
Alternatively run `npm run api-types` locally; override `OPENAPI_URL` when needed.
The openapi-fetch client attaches the tab's JWT to requests. A 401 clears the
session and query cache. The token lives in memory and sessionStorage;
sign out clears both. The role-aware navigation is a presentation guard;
backend authorization must still enforce access to protected data.

`VITE_API_URL` defaults to `/api`. Vite proxies that prefix to
`VITE_API_TARGET` (default http://localhost:8000; Docker uses backend:8000).
For a separate API origin, configure its CORS policy. Vite variables are public,
so never put secrets in them. See `.env.example`.

## Preview data

In development only, MSW checks the backend OpenAPI at startup and supplies
synthetic GET /tasks, /emails and /stats/overview responses only for routes
that are missing. Preview screens show a label. Auth, drafts and health always
use the backend. If OpenAPI is unreachable, no mock handlers start, so failures
are visible. Restart/reload after adding backend routes. Disable previews with
`VITE_ENABLE_MOCKS=false`. Production builds never start MSW.

The temporary read contracts are isolated in `src/api/contracts.ts`; replace
them with generated types when these backend routes are implemented.
Boards and approvals poll every 3 seconds while the tab is active.
Requests show loading, empty and retryable error states. Health failures show
a connection-lost banner; existing data may be stale until reconnection.

## Routes

- /login: real seeded-account login, account selector and inline errors.
- /boards: department filter, priority badges and three task-status columns.
- /approvals: live pending drafts and a read-only draft detail dialog.
- /needs-review: synthetic low-confidence email queue and email detail dialog.
- /branch-screen: larger shared work table across departments.
- /manager: manager/admin overview and department workload bars.
- /settings: account details, API connection configuration and sign out.

All workspace routes require a session. Staff cannot open /manager; managers
and admins see its navigation link. Draft editing/approval, category correction,
and task updates will be wired in their feature tasks; these views are read-only.
