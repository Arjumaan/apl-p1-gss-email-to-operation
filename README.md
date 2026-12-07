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

Open the [dashboard](http://localhost:5173) to see the Operations API connection. Open [n8n](http://localhost:5678) to create the local owner account on first use. Modern n8n uses owner-account authentication. The Compose file passes through the requested legacy basic-auth variables, which modern releases ignore.

Compose reads the synthetic defaults from `infra/.env.example`. Copy it to `infra/.env` for local overrides. Keep database credentials in `DATABASE_URL` and `POSTGRES_PASSWORD` consistent if overriding them. The five default containers have a combined memory limit of 1,664 MiB. GreenMail accepts synthetic SMTP on localhost:3025 and IMAP on localhost:3143.

## Development commands

| Command | Action |
| --- | --- |
| `make up` | Build the images and wait for services to start. |
| `make down` | Stop the project and retain named volumes. |
| `make logs` | Follow service logs. |
| `make seed` | Apply Alembic migrations and insert synthetic demo data. |
| `make test` | Run the FastAPI health test and build the TypeScript dashboard. |
| `make eval` | Check the synthetic fixture manifest. |
| `make demo-reset` | Recreate the containers, clear the in-memory mail server, and rerun the seed. PostgreSQL and n8n volumes persist. |
| `make psql` | Open a PostgreSQL shell. |

Sample emails, classification scoring, and workflow exports are reserved for their implementation tasks. See [AGENTS.md](AGENTS.md) for the contracts and [the demo runbook](docs/DEMO_RUNBOOK.md) for the scaffold walkthrough.

## Demo database and login

Run `make seed` after `make up`. It applies the Alembic migration and seeds the departments, mailboxes, six users, and twelve SLA rules in an idempotent transaction. Tests create and remove a disposable PostgreSQL database and require database-creation permission.

All synthetic demo accounts use password `GssDemo123!`. Staff accounts are `sales.staff@gss.test` and `docs.staff@gss.test`. Managers are `ops.manager@gss.test` and `sales.manager@gss.test`. Administrators are `admin@gss.test` and `backup.admin@gss.test`. This resolves the task's conflicting user counts as two users per role.

POST JSON containing `email` and `password` to `/auth/login` to receive `token` and `user`. The JWT expires after eight hours. Set `JWT_SECRET` in your local `infra/.env` to a secret of at least 32 bytes for signing.
