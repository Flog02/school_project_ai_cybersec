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
