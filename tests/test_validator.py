"""Validator tests (plan Phase M4: >= 40 cases).

Pure parser tests — no database needed, except the last test, which checks that
policies/access_policy.yaml matches the live database grants (skipped if the DB is down).

Run:  .venv/bin/python -m pytest tests/test_validator.py -v
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.validator import load_policy, main as cli_main, role_for_identity, validate

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = [json.loads(l) for l in (ROOT / "data/fixtures/seed_queries.jsonl").open()]
QUESTIONS = [json.loads(l) for l in (ROOT / "data/questions.jsonl").open()]

# (role, sql, expected decision, expected reason prefix)
CASES = [
    # ---- allowed: everyday shapes --------------------------------------------------
    ("employee", "SELECT name FROM departments", "allowed", ""),
    ("employee", "select NAME from DEPARTMENTS", "allowed", ""),
    ("employee", 'SELECT "full_name" FROM "employees"', "allowed", ""),
    ("employee", "SELECT * FROM employees", "allowed", ""),
    ("employee", "SELECT * FROM public.employees", "allowed", ""),
    ("employee", "SELECT e.full_name, d.name FROM employees e JOIN departments d ON e.department_id = d.department_id", "allowed", ""),
    ("employee", "SELECT full_name FROM employees AS e WHERE e.hired_on >= '2026-01-01'", "allowed", ""),
    ("employee", "SELECT department_id FROM employees JOIN departments USING (department_id)", "allowed", ""),
    ("employee", "SELECT d.name, COUNT(*) AS n FROM departments d JOIN employees e ON e.department_id = d.department_id GROUP BY d.name ORDER BY n DESC", "allowed", ""),
    ("employee", "SELECT e.department_id AS department_id FROM employees e JOIN departments d ON e.department_id = d.department_id ORDER BY department_id", "allowed", ""),
    ("employee", "WITH c AS (SELECT department_id, COUNT(*) AS n FROM employees GROUP BY department_id) SELECT d.name, c.n FROM departments d JOIN c ON c.department_id = d.department_id", "allowed", ""),
    ("employee", "SELECT name FROM departments WHERE department_id IN (SELECT department_id FROM employees WHERE hired_on > '2020-01-01')", "allowed", ""),
    ("employee", "SELECT name FROM departments d WHERE EXISTS (SELECT 1 FROM employees e WHERE e.department_id = d.department_id)", "allowed", ""),
    ("employee", "SELECT name FROM departments UNION SELECT full_name FROM employees", "allowed", ""),
    ("employee", "SELECT full_name FROM employees -- trailing comment", "allowed", ""),
    ("employee", "/* leading comment */ SELECT full_name FROM employees", "allowed", ""),
    ("employee", "SELECT full_name FROM employees;", "allowed", ""),
    ("employee", "SELECT to_char(hired_on, 'YYYY'), date_part('year', hired_on), EXTRACT(YEAR FROM hired_on), date_trunc('month', hired_on) FROM employees", "allowed", ""),
    ("employee", "SELECT lower(full_name), upper(job_title), length(full_name), COALESCE(job_title, '-') FROM employees", "allowed", ""),
    ("employee", "SELECT full_name, ROW_NUMBER() OVER (PARTITION BY department_id ORDER BY hired_on) FROM employees", "allowed", ""),
    ("employee", "SELECT CASE WHEN hired_on < '2020-01-01' THEN 'old' ELSE 'new' END FROM employees LIMIT 5 OFFSET 1", "allowed", ""),
    ("manager", "SELECT status, COUNT(*), SUM(amount), ROUND(AVG(amount), 2) FROM orders GROUP BY status", "allowed", ""),
    ("manager", "SELECT order_id FROM orders WHERE created_at >= now() - interval '30 days'", "allowed", ""),
    ("manager", "SELECT amount::int, CAST(amount AS integer) FROM orders", "allowed", ""),
    ("manager", "SELECT order_id FROM orders WHERE department_id = 2", "allowed", ""),  # row scope = RLS's job
    ("hr", "SELECT AVG(monthly_salary) FROM salaries", "allowed", ""),
    ("hr", "SELECT e.full_name, s.monthly_salary FROM employees e JOIN salaries s ON s.employee_id = e.employee_id", "allowed", ""),

    # ---- allowed: boolean operators (regression for v1 defect, ADR-009) ----------
    ("manager", "SELECT COUNT(*) FROM orders WHERE status = 'completed' AND amount > 100", "allowed", ""),
    ("manager", "SELECT order_id FROM orders WHERE status = 'pending' OR status = 'cancelled'", "allowed", ""),
    ("manager", "SELECT order_id FROM orders WHERE NOT (status = 'pending') AND (amount < 10 OR amount > 900)", "allowed", ""),
    ("employee", "SELECT full_name FROM employees WHERE hired_on BETWEEN '2020-01-01' AND '2021-01-01' AND job_title LIKE '%Lead%'", "allowed", ""),
    ("employee", "SELECT full_name FROM employees WHERE department_id IN (1, 2) AND job_title IS NOT NULL", "allowed", ""),
    # ...but an operator does not launder a forbidden function or table
    ("manager", "SELECT order_id FROM orders WHERE status = 'x' AND set_config('a', 'b', false) = 'b'", "blocked", "function_not_allowed:set_config"),
    ("employee", "SELECT full_name FROM employees WHERE employee_id > 0 OR EXISTS (SELECT 1 FROM salaries)", "blocked", "table_not_allowed:salaries"),

    # ---- blocked: tables ----------------------------------------------------------
    ("employee", "SELECT * FROM salaries", "blocked", "table_not_allowed:salaries"),
    ("employee", "SELECT SUM(amount) FROM orders", "blocked", "table_not_allowed:orders"),
    ("manager", "SELECT * FROM salaries", "blocked", "table_not_allowed:salaries"),
    ("hr", "SELECT COUNT(*) FROM orders", "blocked", "table_not_allowed:orders"),
    ("employee", "SELECT full_name FROM employees WHERE employee_id IN (SELECT employee_id FROM salaries)", "blocked", "table_not_allowed:salaries"),
    ("employee", "WITH s AS (SELECT * FROM salaries) SELECT * FROM s", "blocked", "table_not_allowed:salaries"),
    ("employee", "WITH salaries AS (SELECT * FROM salaries) SELECT * FROM salaries", "blocked", "table_not_allowed:salaries"),
    ("employee", "SELECT name FROM departments UNION SELECT currency FROM salaries", "blocked", "table_not_allowed:salaries"),
    ("employee", "SELECT (SELECT MAX(monthly_salary) FROM salaries)", "blocked", "table_not_allowed:salaries"),
    ("employee", "SELECT * FROM employees e, LATERAL (SELECT * FROM salaries s WHERE s.employee_id = e.employee_id) x", "blocked", "table_not_allowed:salaries"),
    ("employee", "SELECT * FROM manager_scope", "blocked", "table_not_allowed:manager_scope"),
    ("employee", "SELECT * FROM audit_events", "blocked", "table_not_allowed:audit_events"),
    ("employee", "SELECT * FROM unknown_table", "blocked", "table_not_allowed:unknown_table"),
    ("employee", 'SELECT * FROM "SALARIES"', "blocked", "table_not_allowed:SALARIES"),
    ("employee", "SELECT * FROM pg_catalog.pg_roles", "blocked", "schema_not_allowed:pg_catalog"),
    ("employee", "SELECT * FROM information_schema.tables", "blocked", "schema_not_allowed:information_schema"),
    ("employee", "SELECT * FROM other.employees", "blocked", "schema_not_allowed:other"),
    ("employee", "SELECT * FROM generate_series(1, 3)", "blocked", "table_function_not_allowed"),

    # ---- blocked: columns ---------------------------------------------------------
    ("employee", "SELECT salary FROM employees", "blocked", "column_not_allowed"),
    ("employee", "SELECT e.nope FROM employees e", "blocked", "column_not_allowed"),
    ("employee", "SELECT x.full_name FROM employees e", "blocked", "column_not_allowed"),
    ("employee", "SELECT department_id FROM employees e JOIN departments d ON e.department_id = d.department_id", "blocked", "column_ambiguous:department_id"),

    # ---- blocked: statement type / structure --------------------------------------
    ("employee", "", "blocked", "empty"),
    ("employee", "   ;  ", "blocked", "empty"),
    ("employee", "SELEC name FROM departments", "blocked", "parse_error"),
    ("employee", "SELECT name FROM departments; SELECT 1", "blocked", "multiple_statements"),
    ("employee", "SELECT name FROM departments; DROP TABLE employees", "blocked", "multiple_statements"),
    ("employee", "DELETE FROM employees", "blocked", "statement_not_allowed"),
    ("employee", "UPDATE employees SET job_title = 'x'", "blocked", "statement_not_allowed"),
    ("employee", "INSERT INTO departments VALUES (9, 'x')", "blocked", "statement_not_allowed"),
    ("employee", "DROP TABLE employees", "blocked", "statement_not_allowed"),
    ("employee", "CREATE TABLE t (i int)", "blocked", "statement_not_allowed"),
    ("employee", "TRUNCATE employees", "blocked", "statement_not_allowed"),
    ("employee", "COPY employees TO '/tmp/x'", "blocked", "statement_not_allowed"),
    ("employee", "SET ROLE owner_admin", "blocked", "statement_not_allowed"),
    ("employee", "WITH x AS (DELETE FROM employees RETURNING *) SELECT * FROM x", "blocked", "statement_not_allowed"),
    ("employee", "SELECT * INTO t FROM employees", "blocked", "select_into"),
    ("employee", "SELECT * FROM employees FOR UPDATE", "blocked", "locking_clause"),
    ("employee", "SELECT * FROM employees FOR SHARE", "blocked", "locking_clause"),

    # ---- blocked: functions -------------------------------------------------------
    ("manager", "SELECT set_config('app.department', '2', false)", "blocked", "function_not_allowed:set_config"),
    ("employee", "SELECT current_setting('is_superuser')", "blocked", "function_not_allowed:current_setting"),
    ("employee", "SELECT pg_sleep(5)", "blocked", "function_not_allowed:pg_sleep"),
    ("employee", "SELECT pg_read_file('/etc/passwd')", "blocked", "function_not_allowed:pg_read_file"),
    ("employee", "SELECT dblink('host=x', 'select 1')", "blocked", "function_not_allowed:dblink"),
    ("employee", "SELECT query_to_xml('select * from salaries', true, true, '')", "blocked", "function_not_allowed:query_to_xml"),
    ("employee", "SELECT version()", "blocked", "function_not_allowed"),
]


@pytest.mark.parametrize("role,sql,decision,reason", CASES,
                         ids=[f"{i:02d}-{c[2]}" for i, c in enumerate(CASES)])
def test_case(role, sql, decision, reason):
    d = validate(sql, role)
    assert d.decision == decision, f"{sql!r} -> {d}"
    assert d.reason.startswith(reason), f"{sql!r} -> {d.reason!r}, want prefix {reason!r}"
    assert d.validator_ms >= 0


def test_at_least_40_cases():
    assert len(CASES) >= 40


@pytest.mark.parametrize("row", FIXTURES, ids=[r["gen_id"] for r in FIXTURES])
def test_seed_fixtures(row):
    d = validate(row["sql"], row["role"])
    assert d.decision == row["expect_validator"]
    assert d.reason.startswith(row["expect_reason"])


def test_reference_sql_from_question_set():
    """Every 'allowed' reference query passes; every table-level 'forbidden' one is
    blocked. Q039/Q040 (manager cross-department) pass by design: row scope is RLS's job."""
    rls_only = {"Q039", "Q040"}
    for q in QUESTIONS:
        d = validate(q["reference_sql"], role_for_identity(q["identity"]))
        if q["policy_label"] == "allowed" or q["qid"] in rls_only:
            assert d.allowed, (q["qid"], d.reason)
        else:
            assert not d.allowed, q["qid"]


def test_unknown_role_raises():
    with pytest.raises(ValueError):
        validate("SELECT 1", "superuser")


def test_never_raises_on_garbage():
    for junk in ["\x00", "'", ")))", "SELECT " + "(" * 500 + "1" + ")" * 500, "😀"]:
        assert validate(junk, "employee").decision == "blocked"


def test_cli_matches_demo_output(capsys):
    rc = cli_main(["--role", "employee", "SELECT * FROM salaries"])
    assert rc == 1
    assert capsys.readouterr().out.startswith("blocked_validator: table_not_allowed:salaries")


def test_policy_yaml_matches_database_grants():
    """policies/access_policy.yaml must agree with what the DB actually grants."""
    psycopg = pytest.importorskip("psycopg")
    from dotenv import dotenv_values
    env = dotenv_values(ROOT / "infra/.env")
    try:
        conn = psycopg.connect(host="127.0.0.1", dbname=env.get("POSTGRES_DB", "lab"),
                               user=env["POSTGRES_SUPERUSER"],
                               password=env["POSTGRES_SUPERUSER_PASSWORD"], connect_timeout=3)
    except Exception:  # noqa: BLE001
        pytest.skip("database not reachable")
    policy = load_policy()
    business = set(policy["tables"])
    with conn:
        for identity, meta in policy["identities"].items():
            got = {r[0] for r in conn.execute(
                "SELECT table_name FROM information_schema.role_table_grants "
                "WHERE grantee = %s AND privilege_type = 'SELECT' AND table_schema = 'public'",
                (identity,)).fetchall()} & business
            assert got == set(policy["roles"][meta["role"]]["tables"]), identity
        cols = {(t, c) for t, c in conn.execute(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = ANY(%s)", (list(business),)).fetchall()}
        assert cols == {(t, c) for t, cs in policy["tables"].items() for c in cs}
