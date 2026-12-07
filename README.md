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
| `make seed` | Execute the seed SQL against PostgreSQL. |
| `make test` | Run the FastAPI health test and build the TypeScript dashboard. |
| `make eval` | Check the synthetic fixture manifest. |
| `make demo-reset` | Recreate the containers, clear the in-memory mail server, and rerun the seed SQL. PostgreSQL and n8n volumes persist. |
| `make psql` | Open a PostgreSQL shell. |

Application migrations, sample emails, classification scoring, and workflow exports are reserved for their implementation tasks. See [AGENTS.md](AGENTS.md) for the contracts and [the demo runbook](docs/DEMO_RUNBOOK.md) for the scaffold walkthrough.
