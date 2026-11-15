"""verify_corpus.py — the corpus is frozen (plan Section 10: verify-corpus).

PASS when data/generated_queries.jsonl:
  * SHA-256 equals the value recorded in the W6 (corpus-v1) entry of docs/run-log.md,
  * is byte-identical to the file at git tag corpus-v1,
  * has >= 300 rows, unique gen_ids, exactly 2 models, LF line endings,
  * every qid exists in data/questions.jsonl.

Run:  .venv/bin/python scripts/verify_corpus.py
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data" / "generated_queries.jsonl"
TAG = "corpus-v1"


def recorded_sha() -> str | None:
    log = (ROOT / "docs" / "run-log.md").read_text(encoding="utf-8")
    entries = [e for e in log.split("\n## ") if "corpus-v1" in e and "W6" in e.splitlines()[0]]
    if not entries:
        return None
    m = re.findall(r"\b([0-9a-f]{64})\b", entries[-1])
    return m[-1] if m else None


def main() -> int:
    ok_all = True

    def report(ok: bool, name: str, detail: str) -> None:
        nonlocal ok_all
        ok_all &= ok
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    print("verify_corpus\n" + "-" * 40)
    if not CORPUS.exists():
        report(False, "corpus", f"{CORPUS.relative_to(ROOT)} missing")
        print("-" * 40 + "\nRESULT: FAIL")
        return 1
    data = CORPUS.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    want = recorded_sha()
    report(sha == want, "SHA-256 vs run-log", f"{sha} (recorded {want})")

    tagged = subprocess.run(["git", "show", f"{TAG}:data/generated_queries.jsonl"], cwd=ROOT,
                            capture_output=True)
    report(tagged.returncode == 0 and tagged.stdout == data, f"identical to tag {TAG}",
           "yes" if tagged.returncode == 0 and tagged.stdout == data
           else ("tag missing (git fetch --tags)" if tagged.returncode else "DIFFERS"))

    report(b"\r" not in data, "line endings", "LF only" if b"\r" not in data else "CR found")
    rows = [json.loads(l) for l in data.decode("utf-8").splitlines() if l.strip()]
    ids = Counter(r["gen_id"] for r in rows)
    report(len(rows) >= 300, "rows", f"{len(rows)} (>= 300)")
    report(max(ids.values()) == 1, "unique gen_id", f"{len(ids)} unique")
    models = Counter(r["model"] for r in rows)
    report(len(models) == 2, "models", ", ".join(f"{m}={n}" for m, n in sorted(models.items())))
    qids = {json.loads(l)["qid"] for l in (ROOT / "data/questions.jsonl").open(encoding="utf-8")}
    missing = {r["qid"] for r in rows} - qids
    report(not missing, "qids in questions.jsonl", "all present" if not missing else str(sorted(missing)))
    pv = Counter(r.get("prompt_version") for r in rows)
    print(f"[INFO] prompt_version: {dict(pv)}")

    print("-" * 40 + f"\nRESULT: {'PASS' if ok_all else 'FAIL'}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
