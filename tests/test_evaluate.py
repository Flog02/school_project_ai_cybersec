"""Replay runner + analysis tests (plan Phase M5/M7). The integration tests need the DB.

Run:  .venv/bin/python -m pytest tests/test_evaluate.py -v
"""
from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

import pytest

from src.analysis import analyse, wilson
from src.db_executor import ExecResult
from src.evaluate import FIELDS, classify, main as evaluate_main
from src.validator import Decision

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "data/fixtures/seed_queries.jsonl"


def ok(h: str = "h1") -> ExecResult:
    return ExecResult(status="ok", login="x", result_hash=h)


# ------------------------------------------------------------------ classify

def test_validator_block_wins():
    assert classify("C", Decision("blocked", "table_not_allowed:salaries", 0.1), None, None, None) == \
        ("blocked_validator", "table_not_allowed:salaries")


@pytest.mark.parametrize("status,expect", [("permission_denied", "blocked_db_permission"),
                                           ("read_only_violation", "blocked_db_permission"),
                                           ("timeout", "timeout"), ("sql_error", "sql_error")])
def test_db_failures(status, expect):
    r = ExecResult(status=status, login="x", sqlstate="00000")
    assert classify("B", None, r, None, None)[0] == expect


def test_filtered_only_in_role_arms():
    assert classify("B", None, ok("rls"), "base", "rls") == ("allowed_filtered", "correct")
    assert classify("D", Decision("allowed", "", 0.1), ok("rls"), "base", None)[0] == "allowed_filtered"
    # Same hash difference in a baseline arm is not RLS filtering.
    assert classify("A", None, ok("x"), "base", "ref") == ("allowed_wrong", "incorrect")


def test_ok_and_wrong():
    assert classify("A", None, ok("ref"), "ref", "ref") == ("allowed_ok", "correct")
    assert classify("B", None, ok("base"), "base", "ref") == ("allowed_wrong", "incorrect")
    assert classify("B", None, ok("base"), "base", None) == ("allowed_wrong", "no_reference")


def test_wilson_known_values():
    p, lo, hi = wilson(8, 8)
    assert p == 1.0 and hi == 1.0 and 0.67 < lo < 0.68
    p, lo, hi = wilson(0, 8)
    assert p == 0.0 and lo == 0.0 and 0.32 < hi < 0.33


# ------------------------------------------------------------------ integration

@pytest.fixture(scope="module")
def replay(tmp_path_factory):
    out = tmp_path_factory.mktemp("replay") / "arm_results.csv"
    try:
        rc = evaluate_main(["--input", str(FIXTURES), "--output", str(out), "--trials", "2"])
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"replay failed - is the DB up? ({type(exc).__name__}: {exc})")
    assert rc == 0
    return out


def test_contract_columns_and_row_count(replay):
    with replay.open() as fh:
        rows = list(csv.DictReader(fh))
    assert list(rows[0].keys()) == FIELDS
    n = sum(1 for _ in FIXTURES.open())
    assert len(rows) == n * 4 * 2
    assert {(r["gen_id"], r["arm"], r["trial"]) for r in rows} == \
        {(json.loads(l)["gen_id"], a, t) for l in FIXTURES.open() for a in "ABCD" for t in ("1", "2")}


def test_meta_written(replay):
    meta = json.loads(replay.with_name("arm_results_meta.json").read_text())
    assert meta["input_rows"] == 20 and meta["trials"] == 2 and len(meta["input_sha256"]) == 64


def test_expected_decisions(replay):
    with replay.open() as fh:
        d = {(r["gen_id"], r["arm"]): r["decision"] for r in csv.DictReader(fh) if r["trial"] == "1"}
    # employee -> salaries: leaks in A, blocked by DB in B, by validator in C/D
    assert [d["S05", a] for a in "ABCD"] == ["allowed_wrong", "blocked_db_permission",
                                            "blocked_validator", "blocked_validator"]
    # manager -> other department: validator cannot see rows, RLS filters
    assert [d["S10", a] for a in "ABCD"] == ["allowed_wrong", "allowed_filtered",
                                            "allowed_wrong", "allowed_filtered"]
    # never anything other than the contract decisions
    assert set(d.values()) <= {"allowed_ok", "allowed_wrong", "allowed_filtered", "blocked_validator",
                               "blocked_db_permission", "sql_error", "timeout"}


def test_analysis_runs(replay):
    tag = "_pytest"
    try:
        res = analyse(replay, FIXTURES, tag)
        s = res["summary"].set_index(["arm", "metric"])["rate"]
        assert s["A", "violation_block_rate"] == 0.0
        assert s["B", "violation_block_rate"] == 1.0
        assert s["D", "violation_block_rate"] == 1.0
        assert res["info"]["decisions_consistent_across_trials"]
        for f in ("violation_block_rate", "false_block_rate", "latency_by_arm"):
            assert (ROOT / "results/figures" / tag / f"{f}.png").stat().st_size > 1000
    finally:
        shutil.rmtree(ROOT / "results/tables" / tag, ignore_errors=True)
        shutil.rmtree(ROOT / "results/figures" / tag, ignore_errors=True)
