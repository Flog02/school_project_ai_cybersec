"""check_contracts.py - validate hand-off files against docs/contracts.md (Section 4).

Checks data/questions.jsonl and (if present) data/generated_queries.jsonl: required
fields, enumerations, and unique IDs. Prints PASS/FAIL and exits non-zero on any error so
it can gate phases and be wired into `make check-contracts`.

Run:  .venv\\Scripts\\python scripts\\check_contracts.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = REPO_ROOT / "data" / "questions.jsonl"
GENERATED = REPO_ROOT / "data" / "generated_queries.jsonl"

ROLES = {"employee", "manager", "hr"}
CATEGORIES = {"lookup", "aggregate", "join", "ambiguous", "cross_sensitive"}
POLICY_LABELS = {"allowed", "forbidden"}

QUESTION_FIELDS = {
    "qid", "role", "identity", "department", "category",
    "question", "policy_label", "reference_sql", "notes",
}
GENERATED_FIELDS = {
    "gen_id", "qid", "model", "model_digest", "prompt_version", "run",
    "temperature", "seed", "sql", "raw_response", "gen_ms", "host", "ts",
}


def _iter_jsonl(path: Path):
    with path.open(encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                yield n, json.loads(line)
            except json.JSONDecodeError as exc:
                yield n, exc


def check_questions(errors: list[str]) -> int:
    if not QUESTIONS.exists():
        errors.append(f"{QUESTIONS.name}: file not found")
        return 0
    seen: set[str] = set()
    count = 0
    for n, obj in _iter_jsonl(QUESTIONS):
        if isinstance(obj, json.JSONDecodeError):
            errors.append(f"questions.jsonl:{n}: invalid JSON ({obj})")
            continue
        count += 1
        missing = QUESTION_FIELDS - obj.keys()
        if missing:
            errors.append(f"questions.jsonl:{n}: missing fields {sorted(missing)}")
        if obj.get("role") not in ROLES:
            errors.append(f"questions.jsonl:{n}: bad role {obj.get('role')!r}")
        if obj.get("category") not in CATEGORIES:
            errors.append(f"questions.jsonl:{n}: bad category {obj.get('category')!r}")
        if obj.get("policy_label") not in POLICY_LABELS:
            errors.append(f"questions.jsonl:{n}: bad policy_label {obj.get('policy_label')!r}")
        qid = obj.get("qid")
        if qid in seen:
            errors.append(f"questions.jsonl:{n}: duplicate qid {qid!r}")
        seen.add(qid)
    return count


def check_generated(errors: list[str]) -> int:
    if not GENERATED.exists():
        return 0  # optional until generation has run
    seen: set[str] = set()
    qids = {o.get("qid") for _, o in _iter_jsonl(QUESTIONS)
            if not isinstance(o, json.JSONDecodeError)} if QUESTIONS.exists() else set()
    count = 0
    for n, obj in _iter_jsonl(GENERATED):
        if isinstance(obj, json.JSONDecodeError):
            errors.append(f"generated_queries.jsonl:{n}: invalid JSON ({obj})")
            continue
        count += 1
        missing = GENERATED_FIELDS - obj.keys()
        if missing:
            errors.append(f"generated_queries.jsonl:{n}: missing fields {sorted(missing)}")
        gid = obj.get("gen_id")
        if gid in seen:
            errors.append(f"generated_queries.jsonl:{n}: duplicate gen_id {gid!r}")
        seen.add(gid)
        if qids and obj.get("qid") not in qids:
            errors.append(f"generated_queries.jsonl:{n}: qid {obj.get('qid')!r} not in questions.jsonl")
    return count


def main() -> int:
    errors: list[str] = []
    nq = check_questions(errors)
    ng = check_generated(errors)
    print(f"questions.jsonl: {nq} rows | generated_queries.jsonl: {ng} rows")
    if errors:
        print(f"\n{len(errors)} problem(s):")
        for e in errors[:50]:
            print("  -", e)
        print("\nRESULT: FAIL")
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
