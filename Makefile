ENV_FILE := $(if $(wildcard infra/.env),infra/.env,infra/.env.example)
COMPOSE := docker compose --env-file "$(ENV_FILE)" -f infra/docker-compose.yml

.PHONY: up down logs seed test eval demo-reset psql
up:
	$(COMPOSE) up --build --wait

down:
	$(COMPOSE) --profile tunnel down

logs:
	$(COMPOSE) logs -f

seed:
	$(COMPOSE) exec -T backend alembic upgrade head
	$(COMPOSE) exec -T backend python /demo/scripts/seed.py

test:
	$(COMPOSE) exec -T backend python -m pytest -q
	$(COMPOSE) exec -T dashboard npm run build

eval:
	$(COMPOSE) exec -T backend python /demo/scripts/eval.py

demo-reset:
	$(COMPOSE) down
	$(MAKE) up
	$(MAKE) seed

psql:
	$(COMPOSE) exec postgres psql -U gss -d gss
