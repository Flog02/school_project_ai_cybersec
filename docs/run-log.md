# Run log (T9-B AI SQL Guard)

Append one entry per session (template from plan Appendix B):
`date time | DEVICE | Phase | Member`, then Goal / Commands / Versions / Result /
Evidence / Problems / Fix / Commit.

---

## 2026-11-15 | WINDOWS | Phase W0 | Member A
Goal:      Inspect the Windows machine; produce findings + an install plan. Change nothing.
Commands:  Get-CimInstance Win32_OperatingSystem/Processor/VideoController ; Get-PSDrive C ;
           Get-Command git/python/code/ollama/winget/docker ; Get-NetConnectionProfile ;
           Get-NetIPAddress ; Get-NetFirewallProfile ; Get-NetTCPConnection -LocalPort 11434
Versions:  git 2.49.0 · python 3.13.1 · VS Code 1.103.2 · winget v1.29.380 · Ollama NOT installed
Result:    PASS (inspection only). Hardware fits plan (i5-1135G7, 7.79 GB RAM, Iris Xe, 149 GB free).
           Missing: Ollama. Flags: Python 3.13 vs pinned 3.12; Wi-Fi profile is Public (W4 needs Private).
Evidence:  docs/setup-windows.md (section W0)
Problems:  none  | Fix: -
Commit:    29c2e24

## 2026-11-15 | WINDOWS | Phase W1 | Member A
Goal:      Install missing tools; create venv + deps; verify environment.
Commands:  winget install --id Ollama.Ollama -e --source winget --silent ;
           setx OLLAMA_MAX_LOADED_MODELS 1 (User scope) ;
           python -m venv .venv ; .venv\Scripts\python -m pip install -r requirements-windows.txt ;
           .venv\Scripts\python -m pip freeze > requirements-windows.lock ;
           .venv\Scripts\python scripts\verify_tools.py
Versions:  Ollama 0.40.16 ; Python 3.13.1 (.venv) ; pip lock = requirements-windows.lock (23 pkgs) ;
           httpx 0.28.1, pydantic 2.14.3, pandas 3.1.1, psutil 7.2.2, pytest 9.2.0, python-dotenv 1.2.4
Result:    PASS - verify_tools: git/python/ollama CLI/ollama API all PASS; GET /api/version -> 0.40.16
Evidence:  scripts/verify_tools.py output; requirements-windows.lock
Problems:  none  | Fix: -
Commit:    bc83b65

## 2026-11-15 | WINDOWS | Phase W2 | Member A
Goal:      Pull two distinct open-weight models; record tags/digests/sizes/licenses.
Commands:  ollama pull qwen2.5-coder:1.5b ; ollama pull llama3.2:3b ; ollama list ;
           GET http://localhost:11434/api/tags ; smoke generation via /api/generate
Versions:  qwen2.5-coder:1.5b @sha256:d7372fd82851... (0.92 GB, Q4_K_M, Apache-2.0) ;
           llama3.2:3b @sha256:a80c4f17acd5... (1.88 GB, Q4_K_M, Llama 3.2 Community)
Result:    PASS - 2 models in `ollama list` with digests recorded in docs/models.md.
           Smoke: qwen2.5-coder produced `SELECT COUNT(*) FROM orders;` in 7.46 s (CPU).
Evidence:  docs/models.md
Problems:  none  | Fix: -
Commit:    b9af278

## 2026-11-15 | WINDOWS | Phase W3 | Member A
Goal:      Prompt (p1), LLM client, SQL extraction + tests, benchmark both models.
Commands:  pytest tests/test_prompt.py ; python scripts/bench_models.py
Versions:  prompt_version p1 ; temperature 0.2 ; seed 101 ; models as in docs/models.md
Result:    PASS - 12/12 unit tests green; bench_windows.csv = 20 rows; all 20 generations
           produced valid SELECTs. qwen2.5-coder:1.5b median 3.46s / p95 9.10s;
           llama3.2:3b median 3.85s / p95 15.88s -> ~21-23 min projected per model for 360.
Evidence:  results/raw/bench_windows.csv ; pytest output
Problems:  peak_ram_mb via psutil is a lower bound (Ollama runs inference in a child
           process the name filter may not fully capture). Not blocking.  | Fix: revisit if
           memory headroom becomes a concern before the full run.
Commit:    (pending)
