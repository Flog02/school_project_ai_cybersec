# Validator and safe executor — Member B (plan Section 5.1, Phase M4)

## Validator — `src/validator.py`

`validate(sql, role) -> Decision(decision, reason, validator_ms)`; never raises on bad SQL.
Policy from `policies/access_policy.yaml` (tables per role, full column catalogue,
function allowlist, identity → role/login). SQLGlot 30.31.0, dialect `postgres`.

Checks, in order (first failure wins, default deny):

| # | Rule | Reason codes |
|---|------|--------------|
| 1 | Parses into exactly one non-empty statement | `empty`, `parse_error`, `multiple_statements` |
| 2 | Top level is SELECT / UNION / INTERSECT / EXCEPT; no write, DDL or utility node anywhere in the tree (catches `WITH x AS (DELETE …)`), no `SELECT INTO`, no `FOR UPDATE/SHARE` | `statement_not_allowed:<node>`, `select_into`, `locking_clause` |
| 3 | Every real table (resolved through aliases and CTE scoping with sqlglot's scope analysis) is in the role's allowlist, unqualified or in `public`; no table functions in FROM; every Table node must be resolved | `table_not_allowed:<t>`, `schema_not_allowed:<s>`, `table_function_not_allowed`, `unresolved_table:<t>`, `unresolved_scope` |
| 4 | Every function is in the allowlist | `function_not_allowed:<f>` |
| 5 | Every column resolves unambiguously to an allowed table (`qualify` against the role's own schema view); `USING` columns and ORDER/GROUP BY output aliases are not ambiguous | `column_ambiguous:<c>`, `column_not_allowed`, `column_unresolved` |

Identifiers follow PostgreSQL rules: unquoted → lower case, quoted → exact
(`"SALARIES"` is a different, unknown table → blocked).

Known limitation (for the paper): the validator only knows tables and columns. Row-level
scope is the database's job — e.g. a manager's `WHERE department_id = 2` (Q039) passes the
validator and is filtered by RLS. A parser allowlist does not prove SQL is safe.

Latency (60 reference queries × 5, warm, M5 Pro): median 0.23 ms, p95 0.53 ms.

CLI (demo): `python -m src.validator --role employee "SELECT * FROM salaries"` →
`blocked_validator: table_not_allowed:salaries`.

## Executor — `src/db_executor.py`

`Executor().execute(sql, identity, arm) -> ExecResult(status, login, rows, columns,
row_count, truncated, result_hash, db_ms, sqlstate, error)`

- **Login from (arm, identity) only**: A/C → `lab_baseline`, B/D → the identity's own login.
  Unknown identities/arms raise; `owner_admin`, `lab_super`, `postgres` are refused.
- `BEGIN READ ONLY` + `SET LOCAL statement_timeout = '3s'`; **always ROLLBACK**.
- **One statement only**: executed with `binary=True`, which forces the extended protocol
  even without parameters, so the server rejects `SELECT 1; COMMIT; DELETE …` (42601).
  (Plain `cursor.execute(sql)` in psycopg 3 uses the simple protocol and *would* run
  several statements — found and fixed during M4.)
- No client-side placeholder processing (`%` in SQL is safe).
- Row cap 1000 (`truncated` flag). `result_hash` = order-insensitive SHA-256 of the rows.
- `db_ms` times only the generated statement (not BEGIN/SET/ROLLBACK).
- One warm connection per login (`warm_up()`), for fair latency measurement.
- `status`: `ok`, `permission_denied` (42501), `read_only_violation` (25006 — PostgreSQL
  checks read-only before privileges, so DML/locking in arm A/B lands here), `timeout`
  (57014), `sql_error` (anything else).

## Fixtures — `data/fixtures/seed_queries.jsonl`

20 hand-written queries shaped like generated-query rows (`gen_id` S01–S20, `qid`,
`identity`, `role`, `sql`) plus `expect_validator`, `expect_reason`, `expect_db_role`.
Covers allowed lookups/aggregates/joins/CTEs, table violations, RLS-filtered cross-department
reads, stacked statements, DML, locking, `set_config`, catalog reads and an ambiguous column.
They let the guardrails and the replay runner be built before Member A's corpus exists.

## Tests

- `tests/test_validator.py` — 75 explicit cases + 20 fixtures + reference-SQL check of all
  60 questions + garbage input + CLI + **policy YAML vs live DB grants and columns**.
- `tests/test_executor.py` — login selection, read-only + timeout, row cap, multi-statement
  rejection, nothing ever committed, `%` handling, error recovery, fixtures in arm B
  (incl. RLS-filtered < baseline), and arm A demonstrating the leak.
