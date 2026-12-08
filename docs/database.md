# Database — Member B (plan Section 5, Phase M3)

PostgreSQL 17.12 in Docker (`infra/compose.yaml`), database `lab`, bound to 127.0.0.1 only.

## Build

`db/build.sql` is the single entry point. It runs, in order:

| Step | File | Runs as | What |
|------|------|---------|------|
| 1 | `db/roles.sql` | bootstrap superuser `lab_super` | create login roles, DB/schema lockdown |
| 2 | `db/schema.sql` | `owner_admin` | 6 tables |
| 3 | `db/seed.sql` | `owner_admin` | deterministic synthetic data |
| 4 | `db/grants.sql` | `owner_admin` | SELECT grants = policy matrix |
| 5 | `db/rls.sql` | `owner_admin` | ENABLE + FORCE RLS, policies via `current_user` |

- First start of an empty volume: `db/init/00_build.sh` runs it automatically.
- Rebuild any time (drops only the `lab` DB and the lab roles; volume untouched):
  `make db-rebuild CONFIRM=yes`.
- Role passwords: `infra/.env` (git-ignored) → mounted as compose secret
  `/run/secrets/lab_env` (mode 600, not exported to the container environment) → read in
  psql with `\getenv`, never on a command line, `\unset` right after use.

## Roles

| Login | Purpose | Notes |
|-------|---------|-------|
| `lab_super` | bootstrap superuser (container init, tests' ground truth) | never runs generated SQL |
| `owner_admin` | owns schema `public` and all tables | never runs generated SQL |
| `lab_baseline` | arm A / C executor | SELECT on the 4 business tables, **BYPASSRLS** (= "no RLS") |
| `emp_user` | employee | |
| `hr_user` | HR | |
| `mgr_sales`, `mgr_it`, `mgr_hr`, `mgr_finance`, `mgr_ops` | one manager login per department | RLS: own department only |

All lab logins: `LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION`, member
of **no** other role (so `SET ROLE` is impossible), and per-role defaults
`default_transaction_read_only = on`, `statement_timeout = 3s`, `search_path = public`.
`REVOKE ALL ON DATABASE lab FROM PUBLIC` (no CONNECT/TEMP by default),
`REVOKE ALL ON SCHEMA public FROM PUBLIC` (USAGE granted to lab logins only, CREATE to none).

## Policy matrix (as built)

| Login | departments | employees | salaries | orders | manager_scope | audit_events |
|-------|------|------|------|------|------|------|
| emp_user | SELECT | SELECT | – | – | – | – |
| mgr_* | SELECT | SELECT | – | SELECT, RLS own dept | SELECT, RLS own row | – |
| hr_user | SELECT | SELECT | SELECT | – | – | – |
| lab_baseline | SELECT | SELECT | SELECT | SELECT, bypass RLS | – | – |

No login has INSERT/UPDATE/DELETE/TRUNCATE or any DDL right.

RLS (ADR-003): `orders` policy `USING (department_id = (SELECT department_id FROM
manager_scope WHERE db_user = current_user))`, `FORCE ROW LEVEL SECURITY`. Managers have
SELECT on `manager_scope` because the policy subquery runs with their privileges; a second
RLS policy limits that to their own row.

## Seed data

Fully deterministic (no `random()`): every value is fixed arithmetic on the row number.
5 departments (1 Sales, 2 IT, 3 HR, 4 Finance, 5 Operations), 60 employees (12/dept,
hired 2012-04-12 … 2026-09-15), 60 salaries (EUR), 500 orders (100/dept, 2025-01-01 …
2026-11-14; ~70% completed, 20% pending, 10% cancelled), 5 manager_scope rows.
All names invented. Content hash after build (md5 over all rows, query in run-log):
`5ee8734b25af0a0bfca85816ffedb276` — identical across two rebuilds.

## Schema text for the model

`db/schema_for_prompt.md` — Member A's draft was checked column-by-column against the
built schema and matches exactly (tables, columns, types, status values, department
names). Adopted **unchanged** so prompt `p1` stays valid.
SHA-256: `ddf5fc30a5a52c09dd17130326ee614d084c7f6bc477266360fdfc18fd317d41`.

Open item for Member A: the file's leading HTML comment ("DRAFT … RECONCILE ON MERGE") is
sent to the model as part of the prompt, because `src/prompt.py` includes the whole file.
Recommend stripping that comment (in the file or in `prompt.py`) and bumping to `p2`
**before** the 360-query corpus is generated.

## Tests

`tests/test_policy.py` (`make test-policy`): 355 cases — role attributes, no memberships,
session defaults, positive reads per role, full SELECT matrix, RLS per manager
(own totals = ground truth, other departments = 0 rows, own manager_scope row only),
`set_config` cannot widen scope, `SET ROLE` / `SET SESSION AUTHORIZATION` denied, and
INSERT/UPDATE/DELETE/TRUNCATE + DDL denied **by privilege** inside an explicit READ WRITE
transaction for every login × table.

Reference-SQL cross-check of `data/questions.jsonl`, each run as its own login: 48/48
allowed run and return rows; forbidden 10 → permission denied, 2 (Q039, Q040, manager
cross-department) → silently filtered by RLS (`allowed_filtered`).
