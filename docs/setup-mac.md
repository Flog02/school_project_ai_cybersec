# Mac setup — Member B (Database & Guardrails)

## M0 — Inspection (2026-11-15, nothing changed)

| Item | Finding |
|------|---------|
| macOS | 26.6.2 (build 25G83) |
| Chip / arch | Apple M5 Pro, arm64 |
| RAM | 24 GB |
| Free disk (/) | 587 GiB |
| Homebrew | 7.0.10 |
| git | 2.55.0 (Homebrew) |
| python3 | 3.14.6 (Homebrew) — no 3.12 / 3.13 present |
| VS Code (`code`) | installed (1.142.0) |
| make | GNU Make 3.81 |
| Docker Desktop | 4.81.0 installed, **not running** (CLI 29.6.1, Compose v5.2.0) |
| Port 5432 / 8501 | free |
| Mac LAN IPv4 | 192.168.100.83 (en0) — record again each session, DHCP may change it |
| Windows ping | not tested yet (WIN_IP unknown at M0) |
| Node / npm | v22.23.4 + v24.18.0 via nvm, but not on PATH: nvm `default -> lts/*` resolves to an uninstalled LTS. Not needed by the project. Fix if wanted: `nvm alias default 24.18.0` |

### Install plan (approved)
1. `open -a Docker` — start Docker Desktop.
2. `brew install python@3.13` — matches Member A's interpreter (ADR-006).
3. `.venv` from python3.13; `pip install -r requirements-mac.txt`; `pip freeze > requirements-mac.lock`.
4. `scripts/verify_tools_mac.py` — PASS/FAIL per tool, including `docker info` and lock-vs-venv check.

Not installed on the Mac (per plan): Ollama, models, native PostgreSQL (it runs in Docker).

## M1 — Install tools (2026-11-15)

Commands:
```sh
open -a Docker
brew install python@3.13
/opt/homebrew/bin/python3.13 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements-mac.txt
.venv/bin/pip freeze > requirements-mac.lock
.venv/bin/python scripts/verify_tools_mac.py
```

Result: `verify_tools_mac.py` → **PASS** (git, python 3.13.18 venv, make, code, docker CLI,
compose, daemon, lock file).

Note: Docker Desktop currently allocates ~7.75 GiB to its VM (default). The plan suggests
4 GB; with 24 GB RAM the default is fine. Lower it in Docker Desktop → Settings → Resources
if memory gets tight.

## Daily use
```sh
open -a Docker                       # if Docker isn't running
source .venv/bin/activate
python scripts/verify_tools_mac.py
```

## M2 — PostgreSQL container (2026-11-15)

- `infra/compose.yaml`: official `postgres:17@sha256:0d938e97…f6ac` (17.12), named volume
  `pgdata`, healthcheck `pg_isready`, port `127.0.0.1:5432:5432` only, `db/init/` mounted
  read-only as init scripts, SCRAM auth for TCP logins.
- Credentials: `infra/.env` (git-ignored, mode 600) generated locally with
  `openssl rand`; `infra/.env.example` has placeholders. Superuser `lab_super`
  (bootstrap only; `owner_admin` and the lab roles are created in M3).

| Command | What it does |
|---------|--------------|
| `make db-up` (`compose up -d --wait`) | start, wait until healthy |
| `make db-ps` | status |
| `docker compose -f infra/compose.yaml logs db` | logs |
| `make db-stop` | stop container, keep it and the data |
| `docker compose -f infra/compose.yaml down` | remove container, **keep** data volume |
| `docker compose -f infra/compose.yaml down -v` | **deletes all data** — ask first |

Init scripts in `db/init/` run only when the volume is empty (first start).

Result: `make verify-db` → **PASS** (healthy, pinned digest, 127.0.0.1:5432 only, SCRAM
TCP login). LAN IP 192.168.100.83:5432 not reachable.

Problem hit: superuser name `pg_super` rejected by initdb (`pg_` prefix is reserved) →
renamed to `lab_super`; the fresh empty volume needed no reset.

## M3 — Schema, roles, RLS, policy tests (2026-11-15)

Details: `docs/database.md`. Files: `db/build.sql`, `db/roles.sql`, `db/schema.sql`,
`db/seed.sql`, `db/grants.sql`, `db/rls.sql`, `db/init/00_build.sh`,
`scripts/db_rebuild.sh`, `tests/test_policy.py`.
Compose now also mounts `db/` read-only at `/lab/db` and `infra/.env` as secret `lab_env`.

```sh
make db-rebuild CONFIRM=yes   # drop + rebuild lab DB and lab roles (volume untouched)
make test-policy              # 355 policy cases
make test                     # all tests (incl. Member A's prompt tests)
```
Result: **PASS** — 366 passed, 1 skipped (mgr_it → SET ROLE mgr_it is not a test case).

## M4 — Validator and safe executor (2026-11-15)

Details: `docs/validator.md`. Files: `policies/access_policy.yaml`, `src/validator.py`,
`src/db_executor.py`, `data/fixtures/seed_queries.jsonl`, `tests/test_validator.py`,
`tests/test_executor.py`.

```sh
make test-guardrails     # validator + executor
make test                # everything
python -m src.validator --role employee "SELECT * FROM salaries"
```
Result: **PASS** — 512 passed, 1 skipped (all suites).

## M5–M7 — Replay, analysis, dashboard, link (2026-11-15)

Details: `docs/evaluation.md`. Files: `src/evaluate.py`, `src/analysis.py`,
`app/dashboard.py`, `.streamlit/config.toml`, `scripts/verify_link.py`, `tests/test_evaluate.py`,
full `Makefile` (setup db-up test generate replay analyse figures verify-link all + helpers).

```sh
make replay-fixtures analyse-fixtures   # works now (20 seed queries)
make replay analyse                     # once data/generated_queries.jsonl (corpus-v1) exists
make verify-link WIN_IP=192.168.100.3   # Mac -> Windows Ollama
make dashboard                          # http://127.0.0.1:8501
```
Result: tests 526 passed / 1 skipped; verify-db PASS; verify-tools PASS; verify-link PASS
(with a WARN: cloud model exposed on Windows).
