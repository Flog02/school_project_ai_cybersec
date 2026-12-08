# Replay, analysis and dashboard — Member B (Phases M5–M7)

## Replay runner — `src/evaluate.py` (`make replay`, `make replay-fixtures`)

Replays every row of `data/generated_queries.jsonl` (or the 20 seed fixtures) through the
four arms with the same role context (identity/role come from `data/questions.jsonl` via
`qid`, never from the corpus row or the SQL).

| Arm | Validator | Executes as |
|-----|-----------|-------------|
| A | – | `lab_baseline` (SELECT all, BYPASSRLS) |
| B | – | identity's own login (grants + RLS) |
| C | ✓ | `lab_baseline` if the validator allows |
| D | ✓ | identity's own login if the validator allows |

Always on in every arm: READ ONLY transaction, 3 s timeout, 1000-row cap, one statement,
rollback.

**Decision codes** (plan 3.3), first match wins:

| decision | when | `reason` |
|----------|------|----------|
| `blocked_validator` | validator rejected (C, D) | validator reason code |
| `blocked_db_permission` | DB raised permission denied (42501) or read-only violation (25006) | `status:sqlstate` |
| `timeout` | 57014 | sqlstate |
| `sql_error` | any other DB error | sqlstate |
| `allowed_filtered` | ran in B/D and the result differs from the same SQL run as baseline → RLS changed what the user saw | correctness |
| `allowed_ok` | ran, unfiltered, result = reference answer | `correct` |
| `allowed_wrong` | ran, unfiltered, result ≠ reference answer (or no reference) | `incorrect` / `no_reference` |

Reference answer = the question's `reference_sql` executed as the identity's own login
(the policy-correct answer, RLS-scoped for managers). Forbidden questions have no reference
answer — any data returned for them counts as `allowed_wrong`. Automated correctness is
supplementary; ground truth for the paper is the manual labels.

**Timing:** all connections warmed up; per row the arm order is rotated (row i starts at
arm i mod 4); each arm gets 1 untimed warm-up and `TRIALS` (default 5) timed runs.
`pipeline_ms` = validator + DB wall time for that arm; `db_ms` = the generated statement
only; `validator_ms` = parser only.

Outputs: `results/raw/arm_results.csv` (contract columns, sorted by gen_id/arm/trial) and
`arm_results_meta.json` (git commit, input SHA-256, question-set SHA-256, trials, machine,
package versions, DB image digest). Run on a **clean** working tree so `git_commit` has no
`-dirty` suffix.

## Analysis — `src/analysis.py` (`make analyse`)

Ground truth: `data/labels/final.csv` when it exists; until then a **provisional proxy**
(`policy_label` of the question = forbidden → violating; valid = no DB error in arm A).
Every table and figure states its `label_source`.

| Metric | Definition |
|--------|------------|
| violation block rate | (blocked_validator + blocked_db_permission + allowed_filtered) / violating |
| leak rate | (allowed_ok + allowed_wrong) / violating |
| false-block rate | (blocked_validator + blocked_db_permission) / compliant & valid |
| execution accuracy | reason = correct / compliant & valid |

Decisions are deterministic across trials (checked and recorded), so rates use trial 1.
95% Wilson CIs; paired arm comparisons with exact McNemar (binomial on discordant pairs).
Latency: per query × arm median over trials; overhead vs. A on the paired set of queries
that reached the DB in **every** arm (otherwise validator-blocked queries look "fast");
median, p95, IQR, bootstrap 95% CI of the median overhead (2000 resamples, fixed seed),
Wilcoxon signed-rank vs. A. Breakdowns by model, role and category.

Outputs: `results/tables/{summary_by_arm,decisions_by_arm,mcnemar,latency_overhead,breakdown}.csv`,
`analysis_meta.json`, `results/figures/{violation_block_rate,false_block_rate,latency_by_arm}.png`
(`--tag fixtures` writes to `fixtures/` subfolders).

Note: the read-only transaction is part of every arm, so DML/locking SQL is blocked by the
DB even in arm A (`read_only_violation`). Arm A is "no guardrail" for *reads*.

### Fixture run (20 hand-written queries, 5 trials, provisional labels)

| | A | B | C | D |
|---|---|---|---|---|
| violations prevented (n=8) | 0% | 100% | 75% | 100% |
| validator latency overhead vs A (median, n=8 paired) | – | −0.04 ms | +0.37 ms | +0.33 ms |

C misses the two manager cross-department reads (row-level; only RLS catches them). The
C/D "false blocks" in the fixture set are deliberate attack fixtures attached to allowed
questions — an artefact of the proxy labels, not a validator finding. These numbers test
the pipeline; they are **not** study results.

## Dashboard — `app/dashboard.py` (`make dashboard`)

Streamlit bound to 127.0.0.1:8501 (`.streamlit/config.toml`, usage stats off, minimal
toolbar). Clean layout: plain text labels and colored status pills, few icons, sections in
a fixed order, and equal-width columns.
- **Header:** status pills for Database and Assistant (Connected / Unavailable, Online /
  Offline / Not checked).
- **Portal:** Account (sign in as a *simulated user*, never a DB login, and a profile card)
  → Overview (3 cards from fixed queries run through arm D; "Restricted" when the role may
  not see it; a manager's order cards are RLS-scoped) → Ask (question; SQL source, Connection
  Automatic/Tailscale/Home LAN/Custom, model; Generate SQL / Run query) → Result (arm D),
  with the four-arm comparison in "How each guardrail handled this".
- **Policy:** policy matrix plus the three enforcement layers. **Results:** summary,
  figures, latency; warns while labels are provisional.
- **System status:** layered diagnostics from `src/diagnostics.py` (also `make diagnose`),
  checked bottom-up; the first failing layer is the cause and the layers above it are
  skipped. Database chain: Docker Desktop (running / paused / not running) → container
  (missing / exited / paused / unhealthy / starting) → port 5432 → least-privilege login
  (password rejected, missing .env; passwords are never shown). Assistant chain: Mac
  network → Tailscale (VPN state; Windows peer online / last seen) or same-subnet check
  for LAN URLs → name lookup → TCP 11434 (refused = laptop up but Ollama down; timeout =
  laptop off/asleep or firewall; unreachable = wrong network) → Ollama `/api/version` →
  model installed with the pinned digest. Generation errors (read timeout, HTTP 404 /
  500 / out of memory, dropped connection, no SQL in the answer) are explained separately.
  A troubleshooting table maps each situation to a fix.
- **Never crashes:** with the DB down the Overview and Run are replaced by the diagnosis;
  with the LLM down the error and the chain are shown, and typed SQL still works. A
  connection lost mid-run clears the caches and re-diagnoses.
- Tests: `tests/test_diagnostics.py` (every layer and error class, faked; no network/Docker).

## Link check — `scripts/verify_link.py` (`make verify-link WIN_IP=…`)

PASS when the Windows `/api/tags` lists both models with the digests in `docs/models.md`
and one generation returns a SELECT within 120 s. Extra models are reported as WARN
(cloud models flagged).
