# AI SQL Guard (T9-B). Mac targets (Member B). More targets added per phase.
PY      := .venv/bin/python
COMPOSE := docker compose -f infra/compose.yaml

.PHONY: verify-tools db-up db-stop db-ps verify-db

verify-tools:
	$(PY) scripts/verify_tools_mac.py

db-up:
	$(COMPOSE) up -d --wait

db-stop:
	$(COMPOSE) stop

db-ps:
	$(COMPOSE) ps

verify-db:
	$(PY) scripts/verify_db.py
