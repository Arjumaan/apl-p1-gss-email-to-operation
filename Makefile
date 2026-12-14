ENV_FILE := $(if $(wildcard infra/.env),infra/.env,infra/.env.example)
COMPOSE := docker compose --env-file "$(ENV_FILE)" -f infra/docker-compose.yml
BACKEND_RUN := $(COMPOSE) run --rm --no-deps -T -v "$(CURDIR):/workspace" -w /workspace
ifeq ($(OS),Windows_NT)
DEMO_SHELL ?= "C:/Program Files/Git/bin/sh.exe"
else
DEMO_SHELL ?= sh
endif

.PHONY: up down logs seed test eval demo-reset demo-test psql api-types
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
	$(BACKEND_RUN) -e DATABASE_URL=evaluation-does-not-use-database backend python -m pytest -q scripts/test_eval.py scripts/test_demo.py scripts/test_llm_health.py
	$(COMPOSE) run --rm --no-deps -T dashboard npm run build

eval:
	$(BACKEND_RUN) $(if $(LLM_MODE),-e LLM_MODE=$(LLM_MODE),) backend python scripts/eval.py $(ARGS)

demo-reset:
	$(DEMO_SHELL) scripts/reset_demo.sh $(ARGS)

demo-test:
	$(DEMO_SHELL) scripts/demo_test.sh $(ARGS)

psql:
	$(COMPOSE) exec postgres psql -U gss -d gss

api-types:
	$(COMPOSE) run --rm --no-deps -T -e OPENAPI_URL=http://backend:8000/openapi.json -e OUTPUT_PATH=/output/schema.d.ts -v "$(CURDIR)/dashboard/src/api:/output" dashboard npm run api-types
