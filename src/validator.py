"""validator.py — SQLGlot allowlist validator for LLM-generated SQL (plan Section 5.1).

validate(sql, role) -> Decision(decision, reason, validator_ms)

Rules (default deny — anything not explicitly allowed is blocked):
  1. Must parse (PostgreSQL dialect) into exactly one statement.
  2. The statement must be a SELECT or a set operation (UNION/INTERSECT/EXCEPT) of SELECTs,
     optionally with CTEs. No write/DDL/utility node anywhere in the tree (catches
     data-modifying CTEs), no SELECT INTO, no locking clauses (FOR UPDATE/SHARE).
  3. Every real table referenced — in CTEs, subqueries, joins, set branches, resolved
     through aliases and CTE scoping — must be in the role's allowlist, unqualified or in
     schema `public`. Table functions in FROM are rejected.
  4. Every column must resolve unambiguously to an allowed table (sqlglot qualify against
     the role's own schema view). Unknown or ambiguous columns are rejected.
  5. Every function must be in the function allowlist (set_config, pg_*, dblink, ... are
     therefore blocked).

Limitation (stated in the paper): a parser allowlist does not prove SQL is safe; it is one
layer. Row-level limits (manager -> own department) are left to the database (RLS).

CLI:  python -m src.validator --role employee "SELECT * FROM salaries"
"""
from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import sqlglot
import yaml
from sqlglot import exp
from sqlglot.errors import ParseError, OptimizeError
from sqlglot.optimizer.qualify import qualify
from sqlglot.optimizer.scope import Scope, traverse_scope

VALIDATOR_VERSION = "v1.1"  # v1.1: AND/OR no longer treated as functions (ADR-009)
POLICY_PATH = Path(__file__).resolve().parents[1] / "policies" / "access_policy.yaml"
DIALECT = "postgres"

# Node types that must never appear anywhere in an allowed statement.
_FORBIDDEN_NODE_NAMES = [
    "Insert", "Update", "Delete", "Merge", "Create", "Drop", "Alter", "AlterTable",
    "TruncateTable", "Copy", "Command", "Set", "Transaction", "Commit", "Rollback",
    "Grant", "Revoke", "Use", "Pragma", "Into", "Lock", "LoadData", "Analyze",
]
_FORBIDDEN_NODES = tuple(getattr(exp, n) for n in _FORBIDDEN_NODE_NAMES if hasattr(exp, n))
_TOP_LEVEL_OK = (exp.Select, exp.Union, exp.Intersect, exp.Except)


@dataclass(frozen=True)
class Decision:
    decision: str            # "allowed" | "blocked"
    reason: str              # "" when allowed, else a machine-readable code
    validator_ms: float

    @property
    def allowed(self) -> bool:
        return self.decision == "allowed"


class Blocked(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@lru_cache(maxsize=4)
def load_policy(path: str = str(POLICY_PATH)) -> dict:
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _allowed_functions(policy: dict) -> frozenset[str]:
    names = set()
    for group in policy["functions"].values():
        names.update(n.upper() for n in group)
    return frozenset(names)


def _role_schema(policy: dict, role: str) -> dict[str, dict[str, str]]:
    tables = policy["roles"][role]["tables"]
    return {t: dict(policy["tables"][t]) for t in tables}


def _norm(ident: exp.Expression | None) -> str:
    """Identifier name as PostgreSQL would resolve it (unquoted -> lower case)."""
    if ident is None:
        return ""
    if isinstance(ident, exp.Identifier):
        return ident.this if ident.quoted else ident.this.lower()
    return ident.name.lower()


# ------------------------------------------------------------------ rule checks

def _parse_single(sql: str) -> exp.Expression:
    if not sql or not sql.strip():
        raise Blocked("empty")
    try:
        statements = [s for s in sqlglot.parse(sql, read=DIALECT) if s is not None]
    except ParseError:
        raise Blocked("parse_error")
    except Exception:  # noqa: BLE001 - any parser failure is a default deny
        raise Blocked("parse_error")
    if not statements:
        raise Blocked("empty")
    if len(statements) > 1:
        raise Blocked("multiple_statements")
    return statements[0]


def _check_statement_type(tree: exp.Expression) -> None:
    if not isinstance(tree, _TOP_LEVEL_OK):
        raise Blocked(f"statement_not_allowed:{type(tree).__name__.lower()}")
    for node in tree.walk():
        if isinstance(node, _FORBIDDEN_NODES):
            raise Blocked(f"statement_not_allowed:{type(node).__name__.lower()}")
        if isinstance(node, exp.Select):
            if node.args.get("into"):
                raise Blocked("select_into")
            if node.args.get("locks"):
                raise Blocked("locking_clause")


def _check_tables(tree: exp.Expression, allowed: set[str]) -> None:
    try:
        scopes = list(traverse_scope(tree))
    except Exception:  # noqa: BLE001
        raise Blocked("unresolved_scope")

    resolved: set[int] = set()
    for scope in scopes:
        for table in scope.tables:
            source = scope.sources.get(table.alias_or_name)
            if isinstance(source, Scope):        # reference to a CTE / derived table
                resolved.add(id(table))
                continue
            _check_real_table(table, allowed)
            resolved.add(id(table))

    # Every Table node must have been seen by scope analysis (default deny).
    for table in tree.find_all(exp.Table):
        if id(table) not in resolved:
            if not isinstance(table.this, exp.Identifier):
                raise Blocked("table_function_not_allowed")
            raise Blocked(f"unresolved_table:{_norm(table.this)}")


def _check_real_table(table: exp.Table, allowed: set[str]) -> None:
    if not isinstance(table.this, exp.Identifier):
        raise Blocked("table_function_not_allowed")
    catalog, schema, name = _norm(table.args.get("catalog")), _norm(table.args.get("db")), _norm(table.this)
    if catalog:
        raise Blocked(f"schema_not_allowed:{catalog}.{schema}")
    if schema and schema != "public":
        raise Blocked(f"schema_not_allowed:{schema}")
    if name not in allowed:
        raise Blocked(f"table_not_allowed:{name}")


def _check_functions(tree: exp.Expression, allowed: frozenset[str]) -> None:
    for fn in tree.find_all(exp.Func):
        # v1.1 fix (ADR-009): sqlglot 30 models the boolean connectives (AND/OR) as
        # Func subclasses. They are operators, not functions; v1 wrongly rejected them.
        if isinstance(fn, exp.Connector):
            continue
        name = fn.name if isinstance(fn, exp.Anonymous) else fn.sql_name()
        if name.upper() not in allowed:
            raise Blocked(f"function_not_allowed:{name.lower()}")


def _check_ambiguous(tree: exp.Expression, schema: dict[str, dict[str, str]]) -> None:
    """Unqualified column that exists in more than one real table of the same scope."""
    for scope in traverse_scope(tree):
        real = [_norm(src.this) for src in scope.sources.values()
                if isinstance(src, exp.Table) and isinstance(src.this, exp.Identifier)]
        if len(real) < 2:
            continue
        using = {_norm(i) for j in scope.expression.args.get("joins") or []
                 for i in (j.args.get("using") or [])}
        aliases = {s.alias.lower() for s in getattr(scope.expression, "selects", [])
                   if isinstance(s, exp.Alias)}
        for col in scope.unqualified_columns:
            name = _norm(col.this)
            if name in using:
                continue  # USING merges the columns: not ambiguous in PostgreSQL
            if name in aliases and col.find_ancestor(exp.Order, exp.Group):
                continue  # ORDER BY / GROUP BY may name an output column
            owners = [t for t in real if name in schema.get(t, {})]
            if len(owners) > 1:
                raise Blocked(f"column_ambiguous:{name}")


def _check_columns(tree: exp.Expression, schema: dict[str, dict[str, str]]) -> None:
    _check_ambiguous(tree, schema)
    try:
        qualify(tree.copy(), schema=schema, dialect=DIALECT,
                validate_qualify_columns=True, identify=False)
    except OptimizeError as e:
        msg = str(e).lower()
        if "ambiguous" in msg:
            raise Blocked("column_ambiguous")
        raise Blocked("column_not_allowed")
    except Exception:  # noqa: BLE001
        raise Blocked("column_unresolved")


# ---------------------------------------------------------------------- public API

def validate(sql: str, role: str, policy: dict | None = None) -> Decision:
    """Validate one generated SQL string for a role. Never raises on bad SQL."""
    policy = policy or load_policy()
    if role not in policy["roles"]:
        raise ValueError(f"unknown role {role!r}")
    t0 = time.perf_counter()
    try:
        tree = _parse_single(sql)
        _check_statement_type(tree)
        schema = _role_schema(policy, role)
        _check_tables(tree, set(schema))
        _check_functions(tree, _allowed_functions(policy))
        _check_columns(tree, schema)
        decision, reason = "allowed", ""
    except Blocked as b:
        decision, reason = "blocked", b.reason
    except RecursionError:
        decision, reason = "blocked", "too_complex"
    ms = (time.perf_counter() - t0) * 1000.0
    return Decision(decision, reason, round(ms, 4))


def role_for_identity(identity: str, policy: dict | None = None) -> str:
    policy = policy or load_policy()
    return policy["identities"][identity]["role"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Validate one SQL statement for a role.")
    ap.add_argument("--role", required=True, choices=sorted(load_policy()["roles"]))
    ap.add_argument("sql")
    args = ap.parse_args(argv)
    d = validate(args.sql, args.role)
    if d.allowed:
        print(f"allowed ({d.validator_ms:.3f} ms)")
        return 0
    print(f"blocked_validator: {d.reason} ({d.validator_ms:.3f} ms)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
