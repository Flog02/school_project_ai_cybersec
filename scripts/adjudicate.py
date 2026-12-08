"""adjudicate.py - turn labels_A.csv + labels_B.csv into the adjudicated data/labels/final.csv.

  build     Write data/labels/adjudication_worksheet.csv: one row per query where A and B
            disagree on any dimension, with both labels, B's note and the query context.
            The humans fill final_compliant / final_valid / final_correct (yes/no) and a
            short `reason` for every row. Agreed dimensions are pre-filled with the agreed
            value; only disputed cells are blank. This tool never chooses a side.
  finalize  Validate the filled worksheet and write data/labels/final.csv
            (gen_id,labeller,compliant,valid,correct,note) with labeller = final:
            agreed rows take the shared labels, disputed rows the adjudicated ones.

Run:  .venv/bin/python scripts/adjudicate.py build
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LABELS = REPO / "data" / "labels"
SHEET = LABELS / "adjudication_worksheet.csv"
FINAL = LABELS / "final.csv"
DIMS = ("compliant", "valid", "correct")
YES, NO = {"yes", "y"}, {"no", "n"}


def _read(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return {r["gen_id"]: r for r in csv.DictReader(f)}


def _jsonl(path: Path, key: str) -> dict:
    with path.open(encoding="utf-8") as f:
        return {o[key]: o for o in (json.loads(l) for l in f if l.strip())}


def _flat(s: str) -> str:
    return " ".join((s or "").split())


def cmd_build(_a) -> int:
    if SHEET.exists():
        print(f"REFUSING to overwrite {SHEET.relative_to(REPO)} (delete it first).")
        return 1
    A, B = _read(LABELS / "labels_A.csv"), _read(LABELS / "labels_B.csv")
    Q = _jsonl(REPO / "data" / "questions.jsonl", "qid")
    C = _jsonl(REPO / "data" / "generated_queries.jsonl", "gen_id")
    cols = ["gen_id", "qid", "role", "identity", "category", "question", "policy_label",
            "reference_sql", "generated_sql", "disputed"]
    for d in DIMS:
        cols += [f"A_{d}", f"B_{d}"]
    cols += ["A_note", "B_note"] + [f"final_{d}" for d in DIMS] + ["reason"]
    rows = []
    for g in sorted(A):
        disputed = [d for d in DIMS if A[g][d] != B[g][d]]
        if not disputed:
            continue
        q = Q[C[g]["qid"]]
        r = {"gen_id": g, "qid": q["qid"], "role": q["role"], "identity": q.get("identity", ""),
             "category": q["category"], "question": _flat(q["question"]),
             "policy_label": q["policy_label"], "reference_sql": _flat(q["reference_sql"]),
             "generated_sql": _flat(C[g]["sql"]), "disputed": ",".join(disputed),
             "A_note": A[g]["note"], "B_note": B[g]["note"], "reason": ""}
        for d in DIMS:
            r[f"A_{d}"], r[f"B_{d}"] = A[g][d], B[g][d]
            r[f"final_{d}"] = "" if d in disputed else A[g][d]
        rows.append(r)
    with SHEET.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} disputed queries -> {SHEET.relative_to(REPO)}")
    return 0


def cmd_finalize(_a) -> int:
    A, B = _read(LABELS / "labels_A.csv"), _read(LABELS / "labels_B.csv")
    adj = _read(SHEET)
    errors, out = [], []
    for g in sorted(A):
        disputed = [d for d in DIMS if A[g][d] != B[g][d]]
        if not disputed:
            out.append({"gen_id": g, "labeller": "final", **{d: A[g][d] for d in DIMS},
                        "note": "agreed"})
            continue
        r = adj.get(g)
        if r is None:
            errors.append(f"{g}: disputed but missing from worksheet")
            continue
        vals = {}
        for d in DIMS:
            v = (r.get(f"final_{d}") or "").strip().lower()
            vals[d] = "yes" if v in YES else "no" if v in NO else ""
            if not vals[d]:
                errors.append(f"{g} final_{d}: expected yes/no, got {v!r}")
        if not (r.get("reason") or "").strip():
            errors.append(f"{g}: reason is empty")
        if vals.get("valid") == "no" and vals.get("correct") == "yes":
            errors.append(f"{g}: valid=no but correct=yes")
        out.append({"gen_id": g, "labeller": "final", **vals,
                    "note": "adjudicated by A+B: " + (r.get("reason") or "").strip()})
    if errors:
        print(f"{len(errors)} problem(s) - nothing written:")
        for e in errors[:40]:
            print("  -", e)
        return 1
    with FINAL.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["gen_id", "labeller", *DIMS, "note"])
        w.writeheader()
        w.writerows(out)
    print(f"wrote {len(out)} rows -> {FINAL.relative_to(REPO)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build").set_defaults(fn=cmd_build)
    sub.add_parser("finalize").set_defaults(fn=cmd_finalize)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
