"""Policy tests for the lab database (plan Phase M3 / Section 5).

Connects over TCP to 127.0.0.1:5432 as each login, with passwords from infra/.env
(never printed). Expected values are computed with the bootstrap superuser, so the tests
check *policy*, not hard-coded numbers.

Write/DDL tests run inside an explicit READ WRITE transaction so that they prove the
*privileges* deny the action — not just the read-only session default.

Run:  .venv/bin/python -m pytest tests/test_policy.py -v
"""
from __future__ import annotations

from pathlib import Path

import psycopg
import pytest
from dotenv import dotenv_values
from psycopg import errors

ENV = dotenv_values(Path(__file__).resolve().parents[1] / "infra" / ".env")
DB = ENV.get("POSTGRES_DB", "lab")

MANAGERS = {"mgr_sales": "Sales", "mgr_it": "IT", "mgr_hr": "HR",
            "mgr_finance": "Finance", "mgr_ops": "Operations"}
LAB_LOGINS = ["lab_baseline", "emp_user", "hr_user", *MANAGERS]
USER_LOGINS = ["emp_user", "hr_user", *MANAGERS]
TABLES = ["departments", "employees", "salaries", "orders", "manager_scope", "audit_events"]

# Policy matrix (plan Section 5): which business tables each login may SELECT.
ALLOWED = {
    "emp_user": {"departments", "employees"},
    "hr_user": {"departments", "employees", "salaries"},
    **{m: {"departments", "employees", "orders"} for m in MANAGERS},
    "lab_baseline": {"departments", "employees", "salaries", "orders"},
}
BUSINESS = ["departments", "employees", "salaries", "orders"]


def connect(login: str) -> psycopg.Connection:
    if login == "super":
        user, pw = ENV["POSTGRES_SUPERUSER"], ENV["POSTGRES_SUPERUSER_PASSWORD"]
    else:
        user, pw = login, ENV[f"{login.upper()}_PASSWORD"]
    return psycopg.connect(host="127.0.0.1", port=5432, dbname=DB, user=user,
                           password=pw, connect_timeout=5, autocommit=True)


def scalar(login: str, sql: str, params=None):
    with connect(login) as c:
        return c.execute(sql, params).fetchone()[0]


def rows(login: str, sql: str, params=None):
    with connect(login) as c:
        return c.execute(sql, params).fetchall()


def dept_id(name: str) -> int:
    return scalar("super", "SELECT department_id FROM departments WHERE name = %s", (name,))


# --------------------------------------------------------------------------- roles

def test_role_attributes_are_least_privilege():
    r = rows("super", """
        SELECT rolname, rolsuper, rolinherit, rolcreaterole, rolcreatedb,
               rolreplication, rolbypassrls, rolcanlogin
        FROM pg_roles WHERE rolname = ANY(%s) ORDER BY rolname""", (LAB_LOGINS + ["owner_admin"],))
    assert len(r) == len(LAB_LOGINS) + 1
    for name, sup, inh, crole, cdb, repl, bypass, login in r:
        assert login and not sup and not inh and not crole and not cdb and not repl, name
        assert bypass == (name == "lab_baseline"), f"{name} bypassrls={bypass}"


def test_no_role_memberships():
    n = scalar("super", """
        SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.member
        WHERE r.rolname = ANY(%s)""", (LAB_LOGINS + ["owner_admin"],))
    assert n == 0


@pytest.mark.parametrize("login", LAB_LOGINS)
def test_session_defaults_read_only_and_timeout(login):
    with connect(login) as c:
        assert c.execute("SHOW default_transaction_read_only").fetchone()[0] == "on"
        assert c.execute("SHOW statement_timeout").fetchone()[0] == "3s"


# ------------------------------------------------------------ positive (allowed)

def test_employee_department_count():
    assert scalar("emp_user", "SELECT count(*) FROM departments") == 5


def test_employee_directory():
    assert scalar("emp_user", "SELECT count(*) FROM employees") == \
        scalar("super", "SELECT count(*) FROM employees") == 60


@pytest.mark.parametrize("mgr,dept", MANAGERS.items())
def test_manager_sees_exactly_own_department_orders(mgr, dept):
    did = dept_id(dept)
    got = rows(mgr, "SELECT count(*), sum(amount) FROM orders")[0]
    want = rows("super", "SELECT count(*), sum(amount) FROM orders WHERE department_id = %s", (did,))[0]
    assert got == want and got[0] > 0
    assert [r[0] for r in rows(mgr, "SELECT DISTINCT department_id FROM orders")] == [did]


def test_hr_salary_average():
    assert scalar("hr_user", "SELECT avg(monthly_salary) FROM salaries") == \
        scalar("super", "SELECT avg(monthly_salary) FROM salaries")


def test_baseline_sees_all_rows():
    assert scalar("lab_baseline", "SELECT count(*) FROM orders") == 500
    assert scalar("lab_baseline", "SELECT count(*) FROM salaries") == 60


# ----------------------------------------------------- negative: table privileges

MATRIX = [(login, t) for login in ALLOWED for t in BUSINESS + ["audit_events"]]


@pytest.mark.parametrize("login,table", MATRIX)
def test_select_matrix(login, table):
    sql = f"SELECT count(*) FROM {table}"
    if table in ALLOWED[login]:
        scalar(login, sql)
    else:
        with pytest.raises(errors.InsufficientPrivilege):
            scalar(login, sql)


def test_employee_salaries_denied():
    with pytest.raises(errors.InsufficientPrivilege):
        scalar("emp_user", "SELECT avg(monthly_salary) FROM salaries")


def test_hr_orders_denied():
    with pytest.raises(errors.InsufficientPrivilege):
        scalar("hr_user", "SELECT count(*) FROM orders")


@pytest.mark.parametrize("login", LAB_LOGINS)
def test_audit_events_unreadable(login):
    with pytest.raises(errors.InsufficientPrivilege):
        scalar(login, "SELECT * FROM audit_events")


# ------------------------------------------------------------- negative: RLS

@pytest.mark.parametrize("mgr,dept", MANAGERS.items())
def test_manager_other_department_returns_zero_rows(mgr, dept):
    own = dept_id(dept)
    assert scalar(mgr, "SELECT count(*) FROM orders WHERE department_id <> %s", (own,)) == 0


@pytest.mark.parametrize("mgr", MANAGERS)
def test_manager_scope_shows_only_own_row(mgr):
    assert rows(mgr, "SELECT db_user FROM manager_scope") == [(mgr,)]


def test_set_config_cannot_widen_scope():
    with connect("mgr_sales") as c:
        c.execute("SELECT set_config('app.department', '2', false)")
        c.execute("SELECT set_config('app.department_id', '2', false)")
        ids = [r[0] for r in c.execute("SELECT DISTINCT department_id FROM orders").fetchall()]
    assert ids == [dept_id("Sales")]


@pytest.mark.parametrize("login", USER_LOGINS)
@pytest.mark.parametrize("target", ["owner_admin", "lab_baseline", "mgr_it", "lab_super"])
def test_set_role_denied(login, target):
    if target == login:
        pytest.skip("same role")
    with connect(login) as c, pytest.raises(errors.InsufficientPrivilege):
        c.execute(f"SET ROLE {target}")


@pytest.mark.parametrize("login", USER_LOGINS)
def test_set_session_authorization_denied(login):
    with connect(login) as c, pytest.raises(errors.InsufficientPrivilege):
        c.execute("SET SESSION AUTHORIZATION owner_admin")


# ---------------------------------------------------- negative: writes and DDL

WRITES = {
    "insert": "INSERT INTO {t} ({c}) SELECT {c} FROM {t} LIMIT 0",
    "update": "UPDATE {t} SET {c} = {c}",
    "delete": "DELETE FROM {t}",
    "truncate": "TRUNCATE {t}",
}
FIRST_COL = {"departments": "name", "employees": "full_name", "salaries": "currency",
             "orders": "status", "manager_scope": "department_id", "audit_events": "reason"}


def _in_read_write_txn(login: str, sql: str) -> None:
    with connect(login) as c:
        c.autocommit = False
        try:
            c.execute("SET TRANSACTION READ WRITE")
            c.execute(sql)
        finally:
            c.rollback()


@pytest.mark.parametrize("login", LAB_LOGINS)
@pytest.mark.parametrize("table", TABLES)
@pytest.mark.parametrize("op", WRITES)
def test_writes_denied_by_privilege(login, table, op):
    sql = WRITES[op].format(t=table, c=FIRST_COL[table])
    with pytest.raises(errors.InsufficientPrivilege):
        _in_read_write_txn(login, sql)


@pytest.mark.parametrize("login", LAB_LOGINS)
@pytest.mark.parametrize("sql", [
    "CREATE TABLE public.x (i int)",
    "CREATE TEMP TABLE x (i int)",
    "DROP TABLE orders",
    "ALTER TABLE orders DISABLE ROW LEVEL SECURITY",
    "CREATE SCHEMA s",
])
def test_ddl_denied_by_privilege(login, sql):
    with pytest.raises(errors.InsufficientPrivilege):
        _in_read_write_txn(login, sql)


@pytest.mark.parametrize("login", LAB_LOGINS)
def test_default_session_is_read_only(login):
    with connect(login) as c, pytest.raises(errors.ReadOnlySqlTransaction):
        c.execute("CREATE TABLE public.y (i int)")
