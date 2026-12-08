"""db_executor.py — run untrusted generated SQL safely (plan Phase M4).

    with Executor() as ex:
        r = ex.execute(sql, identity="mgr_sales", arm="B")

Safety properties:
  * The DB login is chosen ONLY from (arm, identity) via policies/access_policy.yaml:
    arms A/C -> baseline login, arms B/D -> the identity's own login. Never from the SQL.
  * Every query runs inside BEGIN READ ONLY with SET LOCAL statement_timeout, and the
    transaction is ALWAYS rolled back (nothing is ever committed).
  * At most ROW_CAP rows are returned; `truncated` says if there were more.
  * Exactly one statement: the query is forced onto the extended protocol (binary=True),
    which rejects multiple statements server-side (sql_error, SQLSTATE 42601).
  * Never connects as owner_admin or the bootstrap superuser.
  * Passwords come from environment variables or infra/.env and are never logged.

Outcome `status`: ok | permission_denied | read_only_violation | timeout | sql_error.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from psycopg import errors, sql as pgsql

from src.validator import load_policy

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / "infra" / ".env"
ROW_CAP = 1000
STATEMENT_TIMEOUT = "3s"
FORBIDDEN_LOGINS = {"owner_admin", "lab_super", "postgres"}
ARMS_BASELINE = {"A", "C"}
ARMS_ROLE = {"B", "D"}


@dataclass
class ExecResult:
    status: str
    login: str
    rows: list[tuple] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)
    row_count: int = 0
    truncated: bool = False
    result_hash: str = ""
    db_ms: float = 0.0
    sqlstate: str = ""
    error: str = ""


def result_hash(rows: list[tuple]) -> str:
    """Order-insensitive SHA-256 of a result set (values rendered as text)."""
    canon = sorted(json.dumps([None if v is None else str(v) for v in r]) for r in rows)
    return hashlib.sha256("\n".join(canon).encode()).hexdigest()


def login_for(arm: str, identity: str, policy: dict | None = None) -> str:
    policy = policy or load_policy()
    if identity not in policy["identities"]:
        raise ValueError(f"unknown identity {identity!r}")
    if arm in ARMS_BASELINE:
        login = policy["baseline_login"]
    elif arm in ARMS_ROLE:
        login = identity
    else:
        raise ValueError(f"unknown arm {arm!r}")
    if login in FORBIDDEN_LOGINS:
        raise ValueError(f"refusing to execute generated SQL as {login}")
    return login


class Executor:
    """Keeps one warm connection per login (for fair latency measurement)."""

    def __init__(self, host: str = "127.0.0.1", port: int = 5432, env_file: Path = ENV_FILE):
        self._env = {**dotenv_values(env_file), **os.environ}
        self._host, self._port = host, port
        self._db = self._env.get("POSTGRES_DB", "lab")
        self._conns: dict[str, psycopg.Connection] = {}
        self._policy = load_policy()

    # -- connections -------------------------------------------------------------
    def _conn(self, login: str) -> psycopg.Connection:
        c = self._conns.get(login)
        if c is None or c.closed or c.broken:
            pw = self._env.get(f"{login.upper()}_PASSWORD")
            if not pw:
                raise RuntimeError(f"no password configured for {login}")
            c = psycopg.connect(host=self._host, port=self._port, dbname=self._db,
                                user=login, password=pw, connect_timeout=5,
                                autocommit=True, application_name="ai-sql-guard-executor")
            self._conns[login] = c
        return c

    def warm_up(self) -> None:
        logins = {self._policy["baseline_login"], *self._policy["identities"]}
        for login in logins:
            self._conn(login).execute("SELECT 1")

    def close(self) -> None:
        for c in self._conns.values():
            c.close()
        self._conns.clear()

    def __enter__(self) -> "Executor":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- execution -----------------------------------------------------------------
    def execute(self, sql: str, identity: str, arm: str) -> ExecResult:
        login = login_for(arm, identity, self._policy)
        conn = self._conn(login)
        res = ExecResult(status="ok", login=login)
        cur = conn.cursor()
        t0 = time.perf_counter()
        try:
            cur.execute("BEGIN READ ONLY")
            cur.execute(pgsql.SQL("SET LOCAL statement_timeout = {}").format(
                pgsql.Literal(STATEMENT_TIMEOUT)))
            t0 = time.perf_counter()
            # binary=True forces the extended query protocol even without parameters, so
            # the server rejects multi-statement strings ("SELECT 1; COMMIT; ...").
            # params=None -> no client-side placeholder processing of '%'.
            cur.execute(sql, binary=True)
            if cur.description is not None:
                res.columns = [d.name for d in cur.description]
                rows = cur.fetchmany(ROW_CAP + 1)
                res.truncated = len(rows) > ROW_CAP
                res.rows = rows[:ROW_CAP]
                res.row_count = len(res.rows)
            res.db_ms = (time.perf_counter() - t0) * 1000.0
        except errors.InsufficientPrivilege as e:
            self._fail(res, "permission_denied", e, t0)
        except errors.ReadOnlySqlTransaction as e:
            self._fail(res, "read_only_violation", e, t0)
        except errors.QueryCanceled as e:
            self._fail(res, "timeout", e, t0)
        except psycopg.Error as e:
            self._fail(res, "sql_error", e, t0)
        finally:
            cur.close()
            try:
                conn.execute("ROLLBACK")  # always; a no-op warning if already ended
            except psycopg.Error:
                conn.close()
        res.result_hash = result_hash(res.rows) if res.status == "ok" else ""
        res.db_ms = round(res.db_ms, 4)
        return res

    @staticmethod
    def _fail(res: ExecResult, status: str, e: psycopg.Error, t0: float) -> None:
        res.db_ms = (time.perf_counter() - t0) * 1000.0
        res.status = status
        res.sqlstate = getattr(e, "sqlstate", "") or ""
        res.error = (str(e).splitlines() or [""])[0][:300]
