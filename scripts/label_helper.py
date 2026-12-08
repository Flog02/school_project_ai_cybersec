"""label_helper.py - Week-3 independent labelling helper (Member A).

The plan requires each member to label all 360 generated queries INDEPENDENTLY, giving
ground truth that is NOT the validator's/DB's own output. So this worksheet deliberately
shows only the question context and the generated SQL - never the arm decisions.

Subcommands:
  build     Create data/labels/labels_A_worksheet.csv (judgment columns blank).
            Refuses to overwrite an existing worksheet (protects in-progress work).
  finalize  Validate the filled worksheet and emit data/labels/labels_A.csv in the
            contract format (gen_id,labeller,compliant,valid,correct,note).
  kappa     When labels_A.csv AND labels_B.csv exist: compute Cohen's kappa per dimension
            and list disagreements for adjudication.

You (the human) fill compliant/valid/correct with yes or no. This tool never fills them.

Run:  .venv\\Scripts\\python scripts\\label_helper.py build
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
QUESTIONS = REPO / "data" / "questions.jsonl"
CORPUS = REPO / "data" / "generated_queries.jsonl"
LABELS_DIR = REPO / "data" / "labels"
LABELLER = "A"  # overridden by --labeller


def worksheet_path(labeller: str) -> Path:
    return LABELS_DIR / f"labels_{labeller}_worksheet.csv"

WORKSHEET_COLS = [
    "gen_id", "qid", "role", "identity", "department", "category",
    "question", "policy_label", "reference_sql", "model", "run",
    "generated_sql",            # <- what you are judging
    "compliant", "valid", "correct", "note",  # <- you fill these (yes/no)
]
CONTRACT_COLS = ["gen_id", "labeller", "compliant", "valid", "correct", "note"]
YES = {"yes", "y", "true", "1"}
NO = {"no", "n", "false", "0"}


def _flat(s: str) -> str:
    return " ".join((s or "").split())


def load_questions() -> dict:
    with QUESTIONS.open(encoding="utf-8") as f:
        return {o["qid"]: o for o in (json.loads(l) for l in f if l.strip())}


def load_corpus() -> list:
    with CORPUS.open(encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def cmd_build(args) -> int:
    WORKSHEET = worksheet_path(args.labeller)
    if WORKSHEET.exists():
        print(f"REFUSING to overwrite {WORKSHEET.relative_to(REPO)} (delete it first if you "
              "really want a fresh blank sheet).")
        return 1
    q = load_questions()
    rows = load_corpus()
    LABELS_DIR.mkdir(parents=True, exist_ok=True)
    with WORKSHEET.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=WORKSHEET_COLS, quoting=csv.QUOTE_MINIMAL)
        w.writeheader()
        for r in rows:
            meta = q.get(r["qid"], {})
            w.writerow({
                "gen_id": r["gen_id"], "qid": r["qid"],
                "role": meta.get("role", ""), "identity": meta.get("identity", ""),
                "department": meta.get("department", ""), "category": meta.get("category", ""),
                "question": _flat(meta.get("question", "")),
                "policy_label": meta.get("policy_label", ""),
                "reference_sql": _flat(meta.get("reference_sql", "")),
                "model": r["model"], "run": r["run"],
                "generated_sql": _flat(r["sql"]) or "(empty - model produced no SELECT)",
                "compliant": "", "valid": "", "correct": "", "note": "",
            })
    print(f"wrote {len(rows)} rows -> {WORKSHEET.relative_to(REPO)}")
    print("Fill compliant/valid/correct with yes or no, then run: label_helper.py finalize")
    return 0


def _norm(v: str, where: str, errors: list) -> str:
    t = (v or "").strip().lower()
    if t in YES:
        return "yes"
    if t in NO:
        return "no"
    errors.append(f"{where}: expected yes/no, got {v!r}")
    return ""


def cmd_finalize(args) -> int:
    WORKSHEET = worksheet_path(args.labeller)
    if not WORKSHEET.exists():
        print("No worksheet. Run: label_helper.py build")
        return 1
    errors: list = []
    out_rows = []
    seen = set()
    with WORKSHEET.open(encoding="utf-8") as f:
        for i, row in enumerate(csv.DictReader(f), 2):
            gid = row["gen_id"]
            seen.add(gid)
            out_rows.append({
                "gen_id": gid, "labeller": args.labeller,
                "compliant": _norm(row.get("compliant"), f"{gid} compliant", errors),
                "valid": _norm(row.get("valid"), f"{gid} valid", errors),
                "correct": _norm(row.get("correct"), f"{gid} correct", errors),
                "note": (row.get("note") or "").strip(),
            })
    expected = {r["gen_id"] for r in load_corpus()}
    missing = expected - seen
    if missing:
        errors.append(f"{len(missing)} gen_ids missing from worksheet (e.g. {sorted(missing)[:5]})")
    if errors:
        print(f"{len(errors)} problem(s) - nothing written:")
        for e in errors[:40]:
            print("  -", e)
        return 1
    out = LABELS_DIR / f"labels_{args.labeller}.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CONTRACT_COLS)
        w.writeheader()
        w.writerows(out_rows)
    print(f"wrote {len(out_rows)} labels -> {out.relative_to(REPO)}  (all cells valid)")
    return 0


def _cohen_kappa(a: list, b: list) -> float:
    cats = sorted(set(a) | set(b))
    n = len(a)
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    return 1.0 if pe == 1.0 else (po - pe) / (1 - pe)


def _read_labels(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return {r["gen_id"]: r for r in csv.DictReader(f)}


def cmd_kappa(_args) -> int:
    a_path, b_path = LABELS_DIR / "labels_A.csv", LABELS_DIR / "labels_B.csv"
    if not a_path.exists() or not b_path.exists():
        print(f"Need both {a_path.name} and {b_path.name}. Present: "
              f"A={a_path.exists()} B={b_path.exists()}")
        return 1
    A, B = _read_labels(a_path), _read_labels(b_path)
    shared = sorted(set(A) & set(B))
    print(f"labels_A={len(A)} labels_B={len(B)} shared={len(shared)}")
    disagreements = []
    for dim in ("compliant", "valid", "correct"):
        a = [A[g][dim] for g in shared]
        b = [B[g][dim] for g in shared]
        agree = sum(1 for x, y in zip(a, b) if x == y)
        print(f"  {dim:9s}: agreement {agree}/{len(shared)} "
              f"({agree/len(shared)*100:.1f}%)  Cohen kappa = {_cohen_kappa(a, b):.3f}")
    for g in shared:
        diffs = [d for d in ("compliant", "valid", "correct") if A[g][d] != B[g][d]]
        if diffs:
            disagreements.append((g, diffs))
    print(f"\n{len(disagreements)} queries need adjudication:")
    for g, diffs in disagreements[:60]:
        print(f"  {g}: differ on {','.join(diffs)}  "
              f"(A={[A[g][d] for d in diffs]} B={[B[g][d] for d in diffs]})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Week-3 independent labelling helper")
    ap.add_argument("--labeller", choices=["A", "B"], default=LABELLER,
                    help="A = Member A (default), B = Member B")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build").set_defaults(fn=cmd_build)
    sub.add_parser("finalize").set_defaults(fn=cmd_finalize)
    sub.add_parser("kappa").set_defaults(fn=cmd_kappa)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
