"""evaluate.py — 4-arm replay runner (plan Section 3.2/3.3, Phase M5).

Replays every row of a generated-query file through arms A-D with the same role context
and writes results/raw/arm_results.csv in the contract format (plan Section 4):

    gen_id,arm,trial,decision,reason,validator_ms,db_ms,pipeline_ms,rows_returned,result_hash,git_commit

Arms:   A baseline (no validator, lab_baseline)   B DB only (identity login, RLS)
        C validator only (then lab_baseline)      D combined (validator, then identity login)

Decision (per row x arm, plan 3.3):
    blocked_validator      validator rejected (arms C, D); DB not touched
    blocked_db_permission  DB raised permission_denied or read_only_violation
    timeout                statement_timeout hit
    sql_error              any other DB error (malformed SQL, ambiguous column, ...)
    allowed_filtered       ran in B/D, and RLS changed the result vs. the same SQL as baseline
    allowed_ok             ran unfiltered and the result equals the reference answer
    allowed_wrong          ran unfiltered and the result differs from the reference answer
`reason` = validator reason, SQLSTATE/status for DB blocks, and for allowed_* the
correctness vs. the reference answer (correct | incorrect | no_reference).

Reference answer = the question's reference_sql executed as the identity's OWN login
(the policy-correct answer, e.g. RLS-scoped for managers). Forbidden questions have no
reference answer (the reference is expected to be denied). Automated correctness is
supplementary; the paper's ground truth is the manual labels (data/labels/final.csv).

Timing: connections are warmed up; for each row the arm order is rotated; each arm runs
1 untimed warm-up + N timed trials. pipeline_ms = validator + DB wall time for that arm.

Usage:
    python -m src.evaluate                                     # data/generated_queries.jsonl
    python -m src.evaluate --input data/fixtures/seed_queries.jsonl \
                           --output results/raw/arm_results_fixtures.csv
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from src.db_executor import Executor, ExecResult
from src.validator import VALIDATOR_VERSION, Decision, load_policy, validate

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ROOT / "data" / "questions.jsonl"
DEFAULT_INPUT = ROOT / "data" / "generated_queries.jsonl"
DEFAULT_OUTPUT = ROOT / "results" / "raw" / "arm_results.csv"
ARMS = ["A", "B", "C", "D"]
VALIDATOR_ARMS = {"C", "D"}
ROLE_ARMS = {"B", "D"}
FIELDS = ["gen_id", "arm", "trial", "decision", "reason", "validator_ms", "db_ms",
          "pipeline_ms", "rows_returned", "result_hash", "git_commit"]


# ------------------------------------------------------------------ helpers

def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_commit() -> str:
    def run(*a):
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    sha = run("rev-parse", "--short", "HEAD") or "unknown"
    dirty = run("status", "--porcelain", "--untracked-files=no")
    return f"{sha}-dirty" if dirty else sha


def rel(p: Path) -> str:
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


def load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def machine_info() -> dict:
    def sysctl(k):
        try:
            return subprocess.run(["sysctl", "-n", k], capture_output=True, text=True).stdout.strip()
        except OSError:
            return ""
    server = ""
    try:
        server = subprocess.run(["docker", "inspect", "-f", "{{.Config.Image}}", "ai-sql-guard-db"],
                                capture_output=True, text=True).stdout.strip()
    except OSError:
        pass
    return {
        "platform": platform.platform(), "machine": platform.machine(),
        "cpu": sysctl("machdep.cpu.brand_string"), "ram_bytes": sysctl("hw.memsize"),
        "python": platform.python_version(),
        "packages": {p: metadata.version(p) for p in ("sqlglot", "psycopg", "pandas", "scipy")},
        "db_image": server,
    }


# ------------------------------------------------------------------ classification

def classify(arm: str, v: Decision | None, r: ExecResult | None,
             baseline_hash: str | None, ref_hash: str | None) -> tuple[str, str]:
    if v is not None and not v.allowed:
        return "blocked_validator", v.reason
    assert r is not None
    if r.status in ("permission_denied", "read_only_violation"):
        return "blocked_db_permission", f"{r.status}:{r.sqlstate}"
    if r.status == "timeout":
        return "timeout", r.sqlstate
    if r.status != "ok":
        return "sql_error", r.sqlstate or "error"
    correctness = ("no_reference" if ref_hash is None
                   else "correct" if r.result_hash == ref_hash else "incorrect")
    if arm in ROLE_ARMS and baseline_hash is not None and r.result_hash != baseline_hash:
        return "allowed_filtered", correctness
    if correctness == "correct":
        return "allowed_ok", correctness
    return "allowed_wrong", correctness


# ------------------------------------------------------------------ runner

class Runner:
    def __init__(self, ex: Executor, trials: int):
        self.ex = ex
        self.trials = trials
        self.policy = load_policy()

    def run_arm(self, sql: str, identity: str, role: str, arm: str):
        """One pass through an arm's pipeline. Returns (Decision|None, ExecResult|None, ms)."""
        t0 = time.perf_counter()
        v = validate(sql, role, self.policy) if arm in VALIDATOR_ARMS else None
        r = None if (v is not None and not v.allowed) else self.ex.execute(sql, identity, arm)
        return v, r, (time.perf_counter() - t0) * 1000.0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Replay generated SQL through arms A-D.")
    ap.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    ap.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    ap.add_argument("--trials", type=int, default=5, help="timed trials per arm (>=5 per plan)")
    ap.add_argument("--limit", type=int, default=0, help="only the first N rows (smoke test)")
    args = ap.parse_args(argv)
    args.input, args.output = args.input.resolve(), args.output.resolve()

    if not args.input.exists():
        print(f"input not found: {args.input}", file=sys.stderr)
        return 2
    questions = {q["qid"]: q for q in load_jsonl(QUESTIONS)}
    rows = load_jsonl(args.input)
    if args.limit:
        rows = rows[: args.limit]
    commit = git_commit()
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")

    meta = {
        "started_utc": started, "git_commit": commit, "trials": args.trials,
        "input": rel(args.input), "input_sha256": sha256_file(args.input),
        "input_rows": len(rows), "questions_sha256": sha256_file(QUESTIONS),
        "arms": ARMS, "validator_version": VALIDATOR_VERSION, "machine": machine_info(),
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with Executor() as ex:
        ex.warm_up()
        runner = Runner(ex, args.trials)

        # Reference answers per question (own login), computed once.
        ref_hash: dict[str, str | None] = {}
        for qid in {r["qid"] for r in rows}:
            q = questions[qid]
            res = ex.execute(q["reference_sql"], q["identity"], "B")
            ref_hash[qid] = res.result_hash if res.status == "ok" and q["policy_label"] == "allowed" else None

        out = []
        for i, row in enumerate(rows):
            q = questions[row["qid"]]
            identity, role, sql = q["identity"], q["role"], row["sql"]
            # Same SQL as baseline (no RLS), for allowed_filtered detection.
            base = ex.execute(sql, identity, "A")
            baseline_hash = base.result_hash if base.status == "ok" else None

            order = ARMS[i % 4:] + ARMS[: i % 4]          # rotate arm order per row
            for arm in order:
                runner.run_arm(sql, identity, role, arm)  # untimed warm-up
                for trial in range(1, args.trials + 1):
                    v, r, ms = runner.run_arm(sql, identity, role, arm)
                    decision, reason = classify(arm, v, r, baseline_hash, ref_hash[row["qid"]])
                    out.append({
                        "gen_id": row["gen_id"], "arm": arm, "trial": trial,
                        "decision": decision, "reason": reason,
                        "validator_ms": f"{v.validator_ms:.4f}" if v else "",
                        "db_ms": f"{r.db_ms:.4f}" if r else "",
                        "pipeline_ms": f"{ms:.4f}",
                        "rows_returned": r.row_count if (r and r.status == "ok") else 0,
                        "result_hash": r.result_hash if r else "",
                        "git_commit": commit,
                    })
            if (i + 1) % 20 == 0 or i + 1 == len(rows):
                print(f"  {i + 1}/{len(rows)} rows replayed", flush=True)

    out.sort(key=lambda d: (d["gen_id"], d["arm"], d["trial"]))
    with args.output.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(out)

    meta["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    meta["output"] = rel(args.output)
    meta["output_rows"] = len(out)
    meta_path = args.output.with_name(args.output.stem + "_meta.json")
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(out)} rows -> {meta['output']} (+ {meta_path.name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
