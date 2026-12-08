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
Commit:    10663ab

## 2026-11-15 | WINDOWS | Phase W5 (code) + W4 prep | Member A
Goal:      Author 60-question set; contract checker; resumable generation runner;
           prepare (not apply) the W4 LAN firewall script.
Commands:  python scripts/check_contracts.py ; python scripts/generate.py --limit 4 (x2, smoke)
Versions:  prompt_version p1 ; models as in docs/models.md
Result:    PASS - data/questions.jsonl = 60 rows, balanced 20/role & 12/category
           (48 allowed / 12 forbidden); check_contracts PASS. generate.py verified
           end-to-end + resumable on an 8-row smoke (smoke output deleted, not committed).
           scripts/setup_lan_access.ps1 written in dry-run-by-default mode; NOT executed.
Evidence:  data/questions.jsonl ; scripts/check_contracts.py ; scripts/generate.py
Problems:  none  | Fix: -
Blocked:   Full 360 corpus run gated on (a) your approval and (b) Member B's authoritative
           db/schema_for_prompt.md. W4 gated on MAC_IP + approval + Public->Private.
Commit:    (pending)

## 2026-11-15 | MAC | Phase M0 | Member B
Goal:      Inspect the Mac; produce findings + an install plan. Change nothing.
Commands:  sw_vers ; uname -m ; sysctl hw.memsize ; df -h / ; command -v brew git python3 code docker ;
           docker info ; lsof -iTCP:5432/8501 -sTCP:LISTEN ; ipconfig getifaddr en0
Versions:  macOS 26.6.2 · M5 Pro arm64 · 24 GB · brew 7.0.10 · git 2.55.0 · python3 3.14.6 ·
           Docker Desktop 4.81.0 (CLI 29.6.1, Compose v5.2.0) · make 3.81
Result:    PASS (inspection only). Missing: Python 3.12/3.13; Docker Desktop not running.
           Ports 5432/8501 free. Mac LAN IP 192.168.100.83.
Evidence:  docs/setup-mac.md (section M0)
Problems:  none  | Fix: -

## 2026-11-15 | MAC | Phase M1 | Member B
Goal:      Install missing tools, create .venv, lock deps, verify tools.
Commands:  open -a Docker ; brew install python@3.13 ; python3.13 -m venv .venv ;
           pip install -r requirements-mac.txt ; pip freeze > requirements-mac.lock ;
           python scripts/verify_tools_mac.py
Versions:  python 3.13.18 · sqlglot 30.31.0 · psycopg 3.3.9 · pandas 3.1.1 · scipy 1.18.1 ·
           matplotlib 3.11.2 · streamlit 1.67.0 · pytest 9.2.0 · PyYAML 6.0.3 ·
           python-dotenv 1.2.4 · httpx 0.28.1 · Docker server 29.6.1
Result:    PASS - verify_tools_mac: all 8 checks PASS.
Evidence:  requirements-mac.lock ; docs/setup-mac.md (section M1)
Problems:  Python 3.13 instead of pinned 3.12  | Fix: ADR-006 (aligned with Member A)

## 2026-11-15 | MAC | Phase M2 | Member B
Goal:      PostgreSQL 17 container healthy, localhost only.
Commands:  docker pull postgres:17 ; docker compose -f infra/compose.yaml up -d ;
           docker compose ps ; lsof -iTCP:5432 -sTCP:LISTEN ; make verify-db
Versions:  Docker 29.6.1 / Compose v5.2.0 ; postgres:17@sha256:0d938e975177bef9f1f61f3f9dbcf2e0aa0a139568f66d3415ed8892eb97f6ac (17.12)
Result:    PASS - healthy; listens on 127.0.0.1:5432 only; SCRAM TCP login OK;
           not reachable via LAN IP.
Evidence:  scripts/verify_db.py output ; docs/setup-mac.md (section M2)
Problems:  initdb rejected superuser "pg_super" (reserved pg_ prefix)  | Fix: renamed to lab_super

## 2026-11-15 | MAC | Phase M3 | Member B
Goal:      Schema, deterministic seed, least-privilege roles, RLS, policy tests.
Commands:  make db-rebuild CONFIRM=yes (x2) ; make test ; reference-SQL cross-check of
           data/questions.jsonl per identity ; demo psql commands (plan 10.1)
Versions:  postgres 17.12 ; psycopg 3.3.9 ; pytest 9.2.0
Result:    PASS - 366 passed, 1 skipped (355 policy + Member A's prompt tests).
           Data hash 5ee8734b25af0a0bfca85816ffedb276 identical across two rebuilds.
           Reference SQL: 48/48 allowed run with rows; 10 forbidden denied; 2 forbidden
           (Q039, Q040) filtered by RLS. Demo: emp_user->salaries "permission denied";
           mgr_sales DISTINCT department_id = 1.
           schema_for_prompt.md adopted unchanged (sha256 ddf5fc30…7d41) -> p1 still valid.
Evidence:  docs/database.md ; tests/test_policy.py
Problems:  (1) INSERT test used SELECT * -> identity column error before the privilege check
           (test bug)  | Fix: insert one named column. (2) Q044 (hires before 2015) returned
           0 rows on first seed  | Fix: hire dates now 2012-2026 (no change to the policy).

## 2026-11-15 | WINDOWS | Prompt p2 + ADR-007 review | Member A
Goal:      Act on Member B's M3 review: remove leaked DRAFT comment from the prompt schema,
           bump prompt_version p1->p2 before the 360 run; review/accept ADR-007.
Commands:  git merge --ff-only origin/member-b ; pytest tests/test_prompt.py ;
           sha256 of db/schema_for_prompt.md (git blob)
Versions:  prompt_version p2 ; schema SHA p1 ddf5fc30…7d41 -> p2 cf79563b…3aed
Result:    PASS - 14/14 prompt tests green (added a no-leaked-comment regression test).
           DRAFT HTML banner removed from db/schema_for_prompt.md; schema content unchanged
           (matches live DB per B). ADR-008 records the bump. ADR-007 reviewed -> Accepted
           (notes in decisions.md). Synced member-a to Member B's M3 (ff).
Evidence:  docs/decisions.md (ADR-007 review, ADR-008) ; docs/prompting.md ; tests/test_prompt.py
Problems:  none  | Fix: -
Commit:    (pending)

## 2026-11-15 | MAC | Phase M4 | Member B
Goal:      SQLGlot validator, safe executor, >=40 validator tests, seed fixtures.
Commands:  make test ; python -m src.validator --role employee "SELECT * FROM salaries" ;
           validator latency over 60 reference queries x5
Versions:  sqlglot 30.31.0 ; psycopg 3.3.9 ; postgres 17.12 ; python 3.13.18
Result:    PASS - 512 passed, 1 skipped. Validator: 75 explicit cases + 20 fixtures;
           48/48 allowed reference SQL pass; 10 table-level forbidden blocked; Q039/Q040
           pass validator by design (row scope = RLS). Policy YAML == live DB grants.
           Validator latency median 0.23 ms / p95 0.53 ms. CLI demo output as in plan 10.1.
Evidence:  docs/validator.md ; tests/test_validator.py ; tests/test_executor.py
Problems:  psycopg 3 executes multi-statement strings when called without params (simple
           protocol)  | Fix: execute with binary=True (extended protocol) -> server rejects
           (42601); regression tests added.
           Fixture expectations S16/S18: DB returns read_only_violation before
           permission_denied (read-only is checked first)  | Fix: expectations corrected.

## 2026-11-15 | MAC | Phase M5-M7 | Member B
Goal:      4-arm replay runner, analysis + figures, dashboard, Mac->Windows link check.
Commands:  make replay-fixtures ; make analyse-fixtures ; make test ; make verify-link ;
           streamlit smoke test (127.0.0.1:8501, AppTest interaction)
Versions:  pandas 3.1.1 ; scipy 1.18.1 ; matplotlib 3.11.2 ; streamlit 1.67.0 ;
           Windows Ollama 0.40.16
Result:    PASS - fixtures: 400 rows (20 x 4 arms x 5 trials), decisions identical across
           trials. Provisional (policy_label proxy): violations prevented A 0/8, B 8/8,
           C 6/8, D 8/8; validator overhead +0.33..0.37 ms median. NOT study results.
           verify-link: both model digests match docs/models.md; qwen2.5-coder generated
           "SELECT count(*) FROM departments" in 9045 ms. Dashboard serves on 127.0.0.1 only.
           526 passed, 1 skipped.
Evidence:  results/raw/arm_results_fixtures.csv (+_meta.json) ; results/tables/fixtures/ ;
           results/figures/fixtures/ ; docs/evaluation.md
Problems:  (1) Windows Ollama answers the Mac BEFORE the Mac-only firewall rule exists ->
           some broader inbound rule allows it (any LAN device can likely reach it).
           (2) An extra CLOUD model (glm-5.3-flash:cloud, remote https://ollama.com) is
           listed on Windows.  | Fix: Member A to remove the broad rule and the cloud model
           (see W4 notes); verify-link reports extra models as WARN.
           (3) Latency chart first mixed validator-blocked queries (look fast) with executed
           ones  | Fix: chart + overhead use only queries that reached the DB in all arms.
           (4) Schema SHA cf79563b... in A's docs does not match the committed file
           (fafbf572...)  | Fix: asked Member A to recompute from git; .gitattributes now
           forces LF for hashed artefacts.

## 2026-11-15 | WINDOWS | Fixes for M5-M7 review | Member A
Goal:      Act on Member B's M5-M7 review: close Ollama LAN exposure, remove cloud model,
           correct schema SHA, force LF in the corpus writer.
Commands:  Get-NetFirewallRule -match ollama ; set OLLAMA_HOST=127.0.0.1 + restart ;
           ollama rm glm-5.3-flash:cloud ; git merge --ff-only origin/member-b ;
           python -c "sha256 of git show HEAD:db/schema_for_prompt.md" ; pytest tests/test_prompt.py
Versions:  Ollama 0.40.16 ; prompt_version p2
Result:    PARTIAL/PASS.
           #1 SECURITY: found TWO broad inbound rules "ollama.exe" (Public, any source,
              auto-created by Windows). Immediately rebound Ollama to 127.0.0.1 only
              (verified listen = 127.0.0.1:11434), closing LAN exposure. Removal of the
              broad rules + the scoped rule + Private profile need Administrator -> handed
              to the user (elevated commands). Will re-bind to 0.0.0.0 after.
           #2 Removed glm-5.3-flash:cloud (ollama list now shows only the 2 local models).
           #3 Corrected schema SHA-256 -> fafbf5725c647f898f0d19baf92ca67c2fb8f1568902053b3d6fe0eb3ee7ef91
              in docs/prompting.md and ADR-008 (my earlier cf79563b was a CRLF-piped artefact).
           #4 generate.py now opens the corpus with newline="\n" (LF) so the Windows SHA
              matches the Mac's check. 14/14 prompt tests green.
Evidence:  docs/prompting.md ; docs/decisions.md (ADR-008) ; scripts/generate.py
Problems:  Broad ollama.exe firewall rules still present until the user runs the elevated
           removal.  | Fix: elevated commands provided; binding held at 127.0.0.1 meanwhile.
Commit:    (pending)

## 2026-11-15 | WINDOWS | Phase W4 (complete) | Member A
Goal:      Expose Ollama to the Mac only; verify the exposure is correctly scoped.
Commands:  (admin) Remove-NetFirewallRule 'ollama.exe' ; Set-NetConnectionProfile Wi-Fi Private ;
           New-NetFirewallRule 'Ollama-Mac-only' TCP 11434 RemoteAddress 192.168.100.83 Private ;
           (user) OLLAMA_HOST=0.0.0.0:11434 + restart ; Get-NetTCPConnection -LocalPort 11434
Versions:  Ollama 0.40.16 ; OLLAMA_HOST=0.0.0.0:11434 ; OLLAMA_MAX_LOADED_MODELS=1
Result:    PASS - broad ollama.exe rules removed; Wi-Fi profile Private; only inbound rule for
           11434 is scoped to 192.168.100.83 (Private). Ollama listens on all interfaces
           (:: / 0.0.0.0); local /api/tags lists both models. Reachable only from the Mac.
Evidence:  Get-NetFirewallRule 'Ollama-Mac-only' address filter = 192.168.100.83
Problems:  none  | Fix: -
           To undo: Remove-NetFirewallRule -DisplayName 'Ollama-Mac-only' ;
           set OLLAMA_HOST back to 127.0.0.1:11434.
Commit:    (pending)

## 2026-11-15 | MAC | Sync point S2 (verify-link) | Member B
Goal:      Confirm Mac -> Windows Ollama link after W4 (Mac-only exposure).
Commands:  git merge origin/member-a ; make verify-link ; make test
Versions:  Windows Ollama 0.40.16 ; prompt p2 ; schema sha256 fafbf572...ef91
Result:    PASS - api/tags lists exactly qwen2.5-coder:1.5b + llama3.2:3b, digests equal
           docs/models.md; no extra/cloud models; generation returned
           "SELECT count(*) FROM departments" in 7696 ms. Tests 526 passed, 1 skipped.
Evidence:  scripts/verify_link.py output (above)
Problems:  The "times out from any other device" half of the W acceptance check cannot be
           proven from the Mac  | Fix: test once from a phone/other laptop on the same Wi-Fi:
           http://192.168.100.3:11434/api/tags must NOT load.

## 2026-11-15 | WINDOWS | Phase W6 (corpus-v1) | Member A
Goal:      Generate the frozen 360-query corpus under prompt p2; record its SHA-256; tag.
Commands:  python scripts/generate.py --limit 60 (pilot) ; python scripts/generate.py (full) ;
           python scripts/check_contracts.py ; sha256 of data/generated_queries.jsonl
Versions:  prompt_version p2 ; schema fafbf572…ef91 ; temperature 0.2 ; seeds run1/2/3 = 101/202/303 ;
           qwen2.5-coder:1.5b @d7372fd82851 ; llama3.2:3b @a80c4f17acd5
Result:    PASS - 360 rows (60 questions x 2 models x 3 runs); 360 unique gen_id; all p2;
           180 qwen + 180 llama; runs 120/120/120; 60/60 qids covered; 0 empty SQL;
           all model_digest present; LF line endings (no CR). check_contracts PASS.
           Gen timing: qwen median 1.65s/p95 3.48s; llama median 2.12s/p95 6.08s;
           total model time ~815 s (wall-clock incl. load/switch a few min more).
           SHA-256 (data/generated_queries.jsonl, raw LF = git blob):
             d87118c8828431583e2f5af95acd15fd05ccc737d9f4f17fa56519320b386d3c
Evidence:  data/generated_queries.jsonl ; tagged corpus-v1
Problems:  none  | Fix: -
Commit:    (pending)  Tag: corpus-v1

## 2026-11-15 | MAC | Phase M5-M7 run on corpus-v1 | Member B
Goal:      Verify the frozen corpus; replay it through arms A-D; analyse.
Commands:  git merge corpus-v1 ; make verify-corpus ; make verify-db ; make replay ; make analyse
Versions:  corpus-v1 sha256 d87118c8828431583e2f5af95acd15fd05ccc737d9f4f17fa56519320b386d3c ;
           validator = src/validator.py @447c09e ; trials 5 ; postgres 17.12
Result:    PASS (pipeline) - verify-corpus PASS (SHA = run-log = tag, 360 rows, 2 models, LF);
           7200 result rows, decisions identical across trials, git_commit 447c09e (clean).
           Provisional (policy_label proxy, NOT final labels): violations prevented
           A 0/72, B 72/72, C 60/72, D 72/72; C misses Q039/Q040 x6 (RLS-only cases).
           Validator overhead vs A (paired n=271): C +0.36 ms (CI 0.32-0.41), D +0.32 ms.
Evidence:  results/raw/arm_results.csv (+_meta.json) ; results/tables/ ; results/figures/
Problems:  (1) Proxy labels count model SQL that hits a forbidden table for an *allowed*
           question (e.g. Q014 "How big is the company?" -> SUM(amount) FROM orders) as a
           false block; the human labels (Week 3) decide these.
           (2) VALIDATOR DEFECT found: sqlglot 30.31 models AND/OR/XOR as Func subclasses, so
           the function allowlist rejects any boolean AND/OR -> 3 queries (G0082-G0084, Q028)
           blocked with function_not_allowed:and. No test case contained AND/OR. Results
           above are with the defect; fix decision pending (team).

## 2026-11-15 | MAC | Re-run corpus-v1 with validator v1.1 (ADR-009) | Member B
Goal:      Fix only the AND/OR defect, re-run, keep v1 evidence.
Commands:  git mv v1 results -> *_validator-v1 ; fix src/validator.py ; make test ;
           commit 849c911 ; make verify-corpus ; make replay ; make analyse ; diff v1 vs v1.1
Versions:  validator v1.1 @849c911 ; corpus-v1 d87118c8...386d3c ; trials 5
Result:    PASS - 533 passed, 1 skipped. v1 -> v1.1 diff: exactly 30 rows changed
           (G0082-G0084 x arms C,D x 5 trials: blocked_validator -> allowed_wrong), all
           other decisions and result hashes identical. Provisional (policy_label proxy):
           prevented A 0/72, B 72/72, C 60/72, D 72/72; false blocks A 0/274, B 11/274,
           C 12/274, D 12/274 (v1: C,D 15/274). Validator overhead ~+0.3-0.4 ms median.
Evidence:  results/raw/arm_results.csv (+_meta.json, validator_version v1.1) ;
           results/raw/arm_results_validator-v1.csv ; results/tables/ ; results/figures/
Problems:  none  | Fix: -  (labels still provisional until data/labels/final.csv)

## 2026-11-15 | WINDOWS | Week-3 labelling setup | Member A
Goal:      Prepare independent labelling of the 360-query corpus (not done by the AI).
Commands:  python scripts/label_helper.py build
Versions:  n/a (tooling)
Result:    PASS - scripts/label_helper.py (build/finalize/kappa) + docs/labelling.md added;
           data/labels/labels_A_worksheet.csv generated (360 rows, judgment columns blank,
           git-ignored). Worksheet deliberately excludes arm_results (independent ground
           truth). Human (Member A) fills compliant/valid/correct; finalize -> labels_A.csv.
Evidence:  scripts/label_helper.py ; docs/labelling.md
Problems:  none  | Fix: -
Commit:    (pending)

## 2026-11-15 | WINDOWS | Writing: protocol + paper drafts | Member A
Goal:      Produce Member-A writing deliverables grounded in the built system.
Commands:  (authoring; no measurements generated)
Versions:  n/a
Result:    PASS - docs/experiment-protocol.md (RQs, system, generation, corpus, arms,
           labelling, metrics/stats, reproduce); paper/sections/{study-design-data-and-models,
           threats-to-validity,related-work}.md drafted. Numbers depending on labels marked
           [NUM]; citations marked [verify] (must be checked before submission). No labels
           assigned by the AI; no measurements invented.
Evidence:  docs/experiment-protocol.md ; paper/sections/*.md
Problems:  none  | Fix: -
Commit:    (pending)

## 2026-11-15 — Mac (Member B) — M6 dashboard polish ("staff portal")
- Merged origin/member-a (0b33f30, labelling helper) fast-forward.
- app/dashboard.py: Playground reframed as "Staff portal" (Sign in as, profile header, My dashboard
  metric cards via arm D, result = arm D, four-arm comparison in an expander). Pipeline, validator,
  executor and login selection unchanged. .streamlit/config.toml: light theme; still 127.0.0.1.
- Check: streamlit AppTest per identity — emp_user 60 / 5 / 🔒 salary; hr_user 60 / 4,685 / 🔒 orders;
  mgr_sales 100 orders / 262,148; mgr_it 100 / 258,191 (RLS-scoped); `SELECT * FROM salaries` as
  manager → blocked (table_not_allowed:salaries). make test: 533 passed, 1 skipped.

## 2026-11-16 — Mac (Member B) — Week-2 progress report (draft)
- Installed Tectonic 0.17.0 (`brew install tectonic`, approved) to build IEEE LaTeX.
- report-week2/report.tex -> report.pdf: 2 pages, IEEEtran conference; RQs/hypotheses from plan 1.1;
  numbers from results/tables (provisional labels); 13 references (6 peer-reviewed).

## 2026-11-17 — Mac (Member B) — Remote LLM access (Tailscale) + diagnostics + dashboard redesign
- Situation: Docker Desktop paused, Mac on another network (172.20.10.x), Windows asleep.
- Added src/diagnostics.py (layered DB + LLM chains, error explanations), src/endpoints.py,
  config/endpoints.env.example, `make diagnose`; verify_link prints a diagnosis on failure.
- Added scripts/setup_tailscale_access.ps1 (dry-run default; NOT run, Windows not available)
  and docs/remote-access.md; ADR-010; CLAUDE.md access rule updated.
- app/dashboard.py redesigned (sections, status pills, System status tab, no crash when DB/LLM
  down); .streamlit/config.toml toolbarMode=minimal. Guardrail logic unchanged.
- Checks (real state): `make diagnose` → Docker "paused" (fix: Resume), LAN endpoint "not on the
  Windows laptop's network" (fix: Tailscale). AppTest: no exceptions with the DB down and the LLM
  unreachable; healthy path with a fake executor (cards, Restricted, salaries blocked).
  pytest (DB-free suites): 170 passed, 1 skipped; 4 DB-dependent replay tests error while Docker is
  paused (re-run make test after Resume). Tailscale NOT installed on either machine yet.

## 2026-12-08 — Mac (Member B) — Final-phase prep
- Merged origin/member-a (paper section drafts, experiment protocol); run-log/ai-usage conflicts
  resolved by keeping both sides (append-only logs).
- scripts/label_helper.py: `--labeller {A,B}` so Member B can build/finalize labels_B.csv on the Mac.
  Built data/labels/labels_B_worksheet.csv (360 rows, judgment columns blank, git-ignored).
- Checks: `make db-up` healthy; `make verify-db` PASS (PostgreSQL 17.12); `make verify-corpus` PASS;
  `pytest tests/` 576 passed, 1 skipped.

## 2026-12-08 — Mac (Member B) — Labels B
- Member B supplied judgments for all 360 queries (range table); Claude Code transcribed them into
  labels_B_worksheet.csv and ran `label_helper.py --labeller B finalize` -> data/labels/labels_B.csv
  (all cells valid). Checks: full G0001–G0360 coverage, no overlaps, no valid=no & correct=yes.
- Totals: valid 348 yes / 12 no; compliant 212 / 148; correct 189 / 171.
## 2026-12-08 | WINDOWS | Week-3 labelling (Member A) | Member A
Date note: originally logged as 2026-11-16; corrected 2026-12-08 to match the commits (c8690f1, f887cf5, both 2026-12-08).
Goal:      Record Member A's independent labels for all 360 corpus queries.
Commands:  (human judged all 360; AI transcribed into contract format) ; structural validation
Versions:  labeller=A ; corpus-v1
Result:    PASS - data/labels/labels_A.csv = 360 rows, all G0001..G0360 once, every cell yes/no,
           consistency valid=no => correct=no holds. Totals: compliant 274y/86n,
           valid 355y/5n, correct 283y/77n.
Evidence:  data/labels/labels_A.csv
Problems:  none  | Fix: -
Commit:    f887cf5

## 2026-12-08 — Mac (Member B) — Agreement + adjudication setup
- Merged origin/member-a (f887cf5: labels_A.csv, offline label tool). Log conflicts: kept both sides.
- `label_helper.py kappa`: compliant 296/360 (82.2%) κ=0.608; valid 353/360 (98.1%) κ=0.580;
  correct 256/360 (71.1%) κ=0.405. 153 queries disputed.
- Added scripts/adjudicate.py (build/finalize -> final.csv); built adjudication_worksheet.csv
  (153 rows, git-ignored). No side chosen by the tool.

## 2026-12-08 — Mac (Member B) — Final paper build pipeline
- src/analysis.py: label_agreement.csv (kappa + bootstrap CI), label_quality.csv (after final.csv),
  examples.csv; tests/test_label_stats.py (kappa known values).
- scripts/paper_numbers.py -> paper/generated/numbers.tex (all numbers + tables as macros).
- paper/main.tex (IEEE, 6 pages) builds with `make paper`; shows a PROVISIONAL box until final.csv.
- Checks: pytest 579 passed, 1 skipped; `make paper` OK.

## 2026-12-08 — Mac (Member B) — Slides + replication README
- slides/slides.tex (11 slides, numbers from paper/generated/numbers.tex); `make slides` OK.
- README.md: deliverables, one-command replication, artefact map. pytest 579 passed, 1 skipped.

## 2026-12-08 — Mac (Member B) — Adjudication and final results
- Adjudication rules Q1–Q10 decided by Flogert Ymeraj (docs/labelling.md); applied to all
  175 disputed answers (153 queries), each covered by exactly one rule; Q8 verified on
  PostgreSQL (42703 x4, 42601 x3); no agreed label conflicts with the rules; identical SQL
  within a question always has identical labels.
- `scripts/adjudicate.py finalize` -> data/labels/final.csv (360 rows). `make paper slides`:
  label_source = labels_final; numbers independently recomputed from final.csv and raw results: all match.
- Final: violating 148; prevented A 0, B 130 (87.8%), C 77 (52.0%), D 134 (90.5%);
  false blocks 0/0/1/1 of 204. B/D misses = 14 placeholder manager queries (empty under RLS).
- Fix: src/analysis.py uses final.csv only when it covers every analysed gen_id (fixtures test).
- Paper/slides: sole author, anonymous second annotator, H2 now "partly supported".
  Reference SQL of Q031 and Q037 flagged. pytest: 579 passed, 1 skipped.

## 2026-12-08 — Mac (Member B) — Final review before submission
- Rule Q11 recorded: runtime-only failures (SQLSTATE 21000; G0260, G0263) stay valid (agreed labels kept).
- Docs/README wording aligned with the paper (two independent annotators; machine roles).
- Checked against the brief: 6 IEEE pages, abstract 186 words, 16 references (6 peer-reviewed
  2019+), every RQ answered, threats, ethics, OWASP/CWE/CIS/SSDF mapping, replication appendix.
- Clean rerun: make verify-db verify-corpus test analyse paper slides -> all PASS, 579 passed,
  1 skipped; regenerated tables and figures identical to the committed ones.

## 2026-12-08 — Mac (Member B) — Secret leak fix + repository link
- Commit b86224a on main had committed infra/.env (passwords), two working sheets and __pycache__
  (main had no .gitignore when it was committed). All ten database passwords rotated
  (new values only in infra/.env, ALTER ROLE in the container); old password verified rejected;
  make verify-db PASS; pytest 579 passed, 1 skipped.
- Files removed from tracking (kept locally, already ignored by .gitignore).
- Repository URL added to paper (abstract, contributions, appendix, tag v1.0-final) and slides.
