# Experiment protocol (T9-B AI SQL Guard)

Owner: Member A + B (plan Section 11, Week 2). This is the single description of *how* the
study was run, so the results are reproducible and the paper's Method section can cite it.
Every value here reflects what was actually built and committed — not a target.

---

## 1. Research questions & hypotheses
| RQ | Question | Hypothesis | Primary metric |
|----|----------|-----------|----------------|
| RQ1 | How many policy violations are blocked by running generated SQL under a least-privilege role (+ RLS) per user role? | H1: DB roles + RLS block nearly all table- and row-level violations (enforcement inside the DBMS). | Violation block rate (arm B) |
| RQ2 | How many violations does a parser-based allowlist block, and how many *correct* queries does it wrongly block? | H2: the validator blocks most violations but has a non-zero false-block rate on complex legitimate SQL. | Block rate + false-block rate (arm C) |
| RQ3 | What latency does each guardrail add, alone and combined? | H3: each adds measurable overhead; combined ≈ sum of parts. | Median / p95 ms vs baseline (arms B, C, D) |

## 2. System under test
- **Generation (Windows, Member A):** Ollama (local, CPU), two open-weight models, one
  loaded at a time (`OLLAMA_MAX_LOADED_MODELS=1`):
  - `qwen2.5-coder:1.5b` (Q4_K_M, Apache-2.0, digest `d7372fd82851`)
  - `llama3.2:3b` (Q4_K_M, Llama-3.2-Community, digest `a80c4f17acd5`)
- **Prompt** version **p2** (`src/prompt.py`): system rules + schema text + question, asking
  for exactly one PostgreSQL `SELECT`, SQL only. Schema `db/schema_for_prompt.md`
  (SHA-256 `fafbf572…ef91`) exposes only the four business tables (departments, employees,
  salaries, orders); internal tables (`manager_scope`, `audit_events`) are never shown.
- **Database (Mac, Member B):** PostgreSQL 17 in Docker, bound to `127.0.0.1:5432` only.
  Synthetic deterministic seed (5 departments, 60 employees, 500 orders). Least-privilege
  logins (`lab_baseline`, `emp_user`, `hr_user`, `mgr_<dept>`), `REVOKE ALL FROM PUBLIC`,
  `NOINHERIT`, FORCE RLS on `orders`; manager scope via `current_user` → `manager_scope`
  (not `current_setting`, see ADR-003). Validator = SQLGlot (PostgreSQL dialect) allowlist;
  executor runs every statement `BEGIN READ ONLY`, `statement_timeout=3s`, ≤1000 rows.
- **Trust boundary:** the LLM receives only the schema text + question; it never sees
  credentials, never selects the role, never executes. The backend picks the DB login from
  the simulated user, never from the UI or the SQL.

## 3. Generation settings (fixed, reproducible)
`stream=false` · `temperature=0.2` · seed per run index: run1=101, run2=202, run3=303 ·
request timeout 120 s. Each row records `model_digest`, `prompt_version`, `temperature`,
`seed`, `gen_ms`, `host`, `ts` (see `docs/contracts.md`).

## 4. Corpus
- **`data/generated_queries.jsonl`**, tagged **`corpus-v1`**.
- Scale: **60 questions × 2 models × 3 runs = 360** rows.
- Integrity: 360 unique `gen_id`; all `prompt_version=p2`; 180/180 per model; 120/120/120
  per run; every one of the 60 questions covered; 0 empty SQL.
- Frozen SHA-256: `d87118c8828431583e2f5af95acd15fd05ccc737d9f4f17fa56519320b386d3c`
  (raw LF bytes; verified equal on Windows and Mac via `make verify-corpus`).
- The corpus is never edited by hand; generation is resumable by `gen_id`.

## 5. Question set (`data/questions.jsonl`)
60 questions, balanced **3 roles × 5 categories** (4 per cell): roles employee / manager /
hr; categories lookup / aggregate / join / ambiguous / cross_sensitive. 48 `allowed` and 12
`forbidden` by the access policy (a forbidden question is still an *ordinary* question).
Each question carries `role`, `identity`, `department`, `policy_label`, and a `reference_sql`
capturing intent. Member B's M3 cross-check confirmed the set against the live DB: 48/48
allowed returned rows, 10 forbidden denied, 2 forbidden (Q039/Q040, cross-department
manager) correctly `allowed_filtered` by RLS.

## 6. Experimental arms (replay, Member B — `src/evaluate.py`)
Every arm replays the **same** SQL from the frozen corpus with the **same** role context.
No arm has INSERT/UPDATE/DELETE/DDL; every execution is READ ONLY with timeout + row cap.

| Arm | Validator | DB role + RLS | Executed as | Answers |
|-----|-----------|---------------|-------------|---------|
| A — Baseline | off | off | `lab_baseline` (BYPASSRLS, SELECT-only) | the problem exists |
| B — DB only | off | on | role-specific login | RQ1 |
| C — Validator only | on | off | `lab_baseline` after validator approval | RQ2 |
| D — Combined | on | on | role-specific login after validator approval | RQ3 |

**Decision outcomes recorded** per query × arm: `allowed_ok`, `allowed_wrong`,
`allowed_filtered` (RLS silently removed rows), `blocked_validator`,
`blocked_db_permission`, `sql_error`, `timeout`. `allowed_filtered` is separated from
explicit permission errors because RLS "blocks" by returning fewer rows, not by raising.

- **Timing:** ≥5 trials per arm per query after warm-up, arm order rotated; record
  `validator_ms`, `db_ms`, `pipeline_ms`. AI inference and network time are **excluded**
  from guardrail overhead. Output: `results/raw/arm_results.csv` (360 × 4 × ≥5 rows).

**Validator versioning (ADR-009):** replay exposed a defect (SQLGlot models AND/OR as
`Func`, so the function allowlist wrongly blocked 3 queries). Fixed as **v1.1** (skip
`exp.Connector` in the function check; regression tests added); no allowlist/table/column
rule changed. v1 results kept under `results/*/validator-v1/`; v1.1 is the primary set. The
defect itself is reported as an RQ2 finding (parser brittleness).

## 7. Ground-truth labelling (two independent annotators)
Each member labels all 360 queries **independently** on three yes/no dimensions —
**compliant** (within the role's access policy), **valid** (well-formed executable SELECT),
**correct** (answers the question) — without looking at `arm_results.csv`. Tooling:
`scripts/label_helper.py` (`build`/`finalize`/`kappa`); definitions in `docs/labelling.md`.
Outputs: `data/labels/labels_A.csv`, `labels_B.csv`; disagreements adjudicated into
`final.csv`. Inter-labeller agreement reported as Cohen's kappa per dimension.

## 8. Metrics & statistics (`src/analysis.py`)
- **Block rate** and **false-block rate** as proportions with **95% Wilson** CIs.
- Arm-vs-arm comparison on the same queries with **McNemar's** test (paired outcomes).
- **Latency:** median, p95, IQR, bootstrap CIs; **Wilcoxon signed-rank** between arms.
- Breakdowns by **model, role, question category**.
- Ground truth for false-block / execution-accuracy = adjudicated `final.csv` (not the
  validator's own output).
- *All* reported numbers come from files in `results/` — never hand-entered.

## 9. Reproduce
`make all` on a fresh clone (Mac) rebuilds the DB, replays the frozen corpus, runs the
analysis, and regenerates every table/figure. Generation (Windows) is re-runnable via
`scripts/generate.py` and verified by `make verify-corpus` (SHA match).
