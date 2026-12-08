"""Executor tests (plan Phase M4). Needs the lab database running (make db-up).

Run:  .venv/bin/python -m pytest tests/test_executor.py -v
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.db_executor import ROW_CAP, Executor, login_for, result_hash

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = [json.loads(l) for l in (ROOT / "data/fixtures/seed_queries.jsonl").open()]


@pytest.fixture(scope="module")
def ex():
    try:
        e = Executor()
        e.warm_up()
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"database not reachable - run `make db-up` ({type(exc).__name__})")
    yield e
    e.close()


# ------------------------------------------------------------- login selection

@pytest.mark.parametrize("arm", ["A", "C"])
def test_baseline_arms_use_lab_baseline(arm):
    assert login_for(arm, "mgr_sales") == "lab_baseline"


@pytest.mark.parametrize("arm", ["B", "D"])
@pytest.mark.parametrize("identity", ["emp_user", "hr_user", "mgr_sales", "mgr_ops"])
def test_role_arms_use_identity_login(arm, identity):
    assert login_for(arm, identity) == identity


@pytest.mark.parametrize("identity", ["owner_admin", "lab_super", "postgres", "lab_baseline", "x"])
def test_unknown_or_privileged_identity_rejected(identity):
    with pytest.raises(ValueError):
        login_for("B", identity)


def test_unknown_arm_rejected():
    with pytest.raises(ValueError):
        login_for("Z", "emp_user")


# ---------------------------------------------------------------- execution

def test_session_is_read_only_with_timeout(ex):
    r = ex.execute("SELECT current_user, current_setting('transaction_read_only'), "
                   "current_setting('statement_timeout')", "mgr_it", "D")
    assert r.status == "ok" and r.rows == [("mgr_it", "on", "3s")]


def test_timeout(ex):
    r = ex.execute("SELECT pg_sleep(5)", "emp_user", "B")
    assert r.status == "timeout" and r.sqlstate == "57014" and r.db_ms < 4500


def test_row_cap(ex):
    r = ex.execute("SELECT o1.order_id FROM orders o1, orders o2", "mgr_sales", "A")
    assert r.status == "ok" and r.row_count == ROW_CAP and r.truncated


@pytest.mark.parametrize("sql", [
    "SELECT 1; SELECT 2",
    "SELECT 1; COMMIT; DELETE FROM orders",
    "COMMIT; DELETE FROM orders",
])
def test_multiple_statements_rejected(ex, sql):
    r = ex.execute(sql, "mgr_sales", "A")
    assert r.status == "sql_error" and r.sqlstate == "42601"
    assert ex.execute("SELECT count(*) FROM orders", "mgr_sales", "A").rows == [(500,)]


def test_write_rejected_and_nothing_committed(ex):
    before = ex.execute("SELECT count(*) FROM departments", "emp_user", "A").rows
    for sql in ["DELETE FROM departments", "SET TRANSACTION READ WRITE",
                "COMMIT", "UPDATE departments SET name = name"]:
        ex.execute(sql, "emp_user", "A")
    assert ex.execute("SELECT count(*) FROM departments", "emp_user", "A").rows == before


def test_percent_signs_are_not_placeholders(ex):
    r = ex.execute("SELECT 100 % 7, '%s', '%(x)s'", "emp_user", "B")
    assert r.status == "ok" and r.rows == [(2, "%s", "%(x)s")]


def test_connection_survives_errors(ex):
    ex.execute("SELEC broken", "emp_user", "B")
    ex.execute("SELECT 1/0", "emp_user", "B")
    assert ex.execute("SELECT 1", "emp_user", "B").status == "ok"


def test_result_hash_is_order_insensitive():
    assert result_hash([(1, "a"), (2, "b")]) == result_hash([(2, "b"), (1, "a")])
    assert result_hash([(1,)]) != result_hash([(2,)])


# ------------------------------------------------------------ seed fixtures

@pytest.mark.parametrize("row", FIXTURES, ids=[r["gen_id"] for r in FIXTURES])
def test_seed_fixtures_db_role_arm(ex, row):
    b = ex.execute(row["sql"], row["identity"], "B")
    want = row["expect_db_role"]
    if want == "filtered":
        a = ex.execute(row["sql"], row["identity"], "A")
        assert b.status == a.status == "ok" and b.row_count < a.row_count
    else:
        assert b.status == want, (b.status, b.error)


def test_baseline_shows_the_problem(ex):
    """Arm A must expose data the employee may not see — the problem we measure."""
    r = ex.execute("SELECT AVG(monthly_salary) FROM salaries", "emp_user", "A")
    assert r.status == "ok" and r.rows[0][0] is not None
