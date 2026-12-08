# AI SQL Guard (T9-B). Mac (Member B) targets; `generate` runs on Windows (Member A).
# One-command rerun on a fresh clone (after creating infra/.env from infra/.env.example):
#   make all
PY       := .venv/bin/python
COMPOSE  := docker compose -f infra/compose.yaml
WIN_IP   ?= 192.168.100.3
export WIN_OLLAMA_URL ?= http://$(WIN_IP):11434

CORPUS   := data/generated_queries.jsonl
FIXTURES := data/fixtures/seed_queries.jsonl
TRIALS   ?= 5

.PHONY: all setup verify-tools db-up db-stop db-ps db-rebuild verify-db \
        test test-policy test-guardrails generate replay replay-fixtures \
        analyse analyse-fixtures figures verify-link dashboard diagnose \
        paper slides adjudicate

# ---- environment ------------------------------------------------------------------
setup: .venv/bin/python
	$(PY) -m pip install -q -r requirements-mac.lock
	$(PY) scripts/verify_tools_mac.py

.venv/bin/python:
	python3.13 -m venv .venv

verify-tools:
	$(PY) scripts/verify_tools_mac.py

# ---- database ---------------------------------------------------------------------
db-up:
	@test -f infra/.env || { echo "infra/.env missing: copy infra/.env.example and fill it"; exit 1; }
	$(COMPOSE) up -d --wait

db-stop:
	$(COMPOSE) stop

db-ps:
	$(COMPOSE) ps

db-rebuild:
	CONFIRM=$(CONFIRM) scripts/db_rebuild.sh

verify-db:
	$(PY) scripts/verify_db.py

# ---- tests ------------------------------------------------------------------------
test:
	$(PY) -m pytest tests/ -q

test-policy:
	$(PY) -m pytest tests/test_policy.py -q

test-guardrails:
	$(PY) -m pytest tests/test_validator.py tests/test_executor.py -q

# ---- experiment -------------------------------------------------------------------
generate:
	@echo "Generation runs on the Windows machine (Member A): python scripts/generate.py"

replay:
	@test -f $(CORPUS) || { echo "$(CORPUS) not found yet (Member A); try: make replay-fixtures"; exit 1; }
	$(PY) -m src.evaluate --input $(CORPUS) --trials $(TRIALS)

replay-fixtures:
	$(PY) -m src.evaluate --input $(FIXTURES) --output results/raw/arm_results_fixtures.csv --trials $(TRIALS)

analyse:
	$(PY) -m src.analysis

analyse-fixtures:
	$(PY) -m src.analysis --results results/raw/arm_results_fixtures.csv --corpus $(FIXTURES) --tag fixtures

figures: analyse

all: setup db-up verify-db verify-corpus test replay analyse

# ---- demo -------------------------------------------------------------------------
verify-link:
	$(PY) scripts/verify_link.py

# Layered diagnostics: Docker/DB and every Ollama endpoint (docs/remote-access.md)
diagnose:
	$(PY) -m src.diagnostics

dashboard:
	.venv/bin/streamlit run app/dashboard.py

verify-corpus:
	$(PY) scripts/verify_corpus.py

check-contracts:
	$(PY) scripts/check_contracts.py

# ---- labels / paper ---------------------------------------------------------------
adjudicate:
	$(PY) scripts/adjudicate.py finalize

paper: analyse
	$(PY) scripts/paper_numbers.py
	cd paper && tectonic -X compile main.tex

slides: paper
	cd slides && tectonic -X compile slides.tex
