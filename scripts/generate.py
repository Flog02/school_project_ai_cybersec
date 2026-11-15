"""generate.py - Text-to-SQL generation runner (Member A, Phase W5/W6).

For each question x model x run with fixed seeds, calls the local Ollama and appends one
line to data/generated_queries.jsonl in the exact contract format (docs/contracts.md).

Properties:
- Resumable: skips any (qid, model, run) already present (keyed by gen_id).
- One model loaded at a time: processes model-by-model and unloads between.
- Deterministic gen_id: assigned over a fixed (model, question, run) ordering.
- Never edits existing rows by hand.

Examples:
  .venv\\Scripts\\python scripts\\generate.py --limit 4      # smoke
  .venv\\Scripts\\python scripts\\generate.py --limit 60     # pilot
  .venv\\Scripts\\python scripts\\generate.py                # full 360 (needs approval)
"""
from __future__ import annotations

import argparse
import json
import platform
import socket
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.llm_client import generate_sql, get_model_digest  # noqa: E402

QUESTIONS = REPO_ROOT / "data" / "questions.jsonl"
OUT = REPO_ROOT / "data" / "generated_queries.jsonl"

MODELS = ["qwen2.5-coder:1.5b", "llama3.2:3b"]
RUN_SEEDS = {1: 101, 2: 202, 3: 303}  # fixed seed per run index
TEMPERATURE = 0.2
HOST = "http://localhost:11434"


def load_questions() -> list[dict]:
    with QUESTIONS.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_done_gen_ids() -> set[str]:
    if not OUT.exists():
        return set()
    done = set()
    with OUT.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    done.add(json.loads(line)["gen_id"])
                except (json.JSONDecodeError, KeyError):
                    pass
    return done


def build_plan(questions: list[dict], models: list[str], runs: list[int]) -> list[dict]:
    """Deterministic task list with stable gen_ids (G0001..)."""
    plan = []
    idx = 0
    for model in models:
        for q in questions:
            for run in runs:
                idx += 1
                plan.append({
                    "gen_id": f"G{idx:04d}", "qid": q["qid"], "question": q["question"],
                    "model": model, "run": run, "seed": RUN_SEEDS[run],
                })
    return plan


def unload(model: str) -> None:
    try:
        httpx.post(f"{HOST}/api/generate",
                   json={"model": model, "prompt": "", "keep_alive": 0}, timeout=30)
    except Exception:  # noqa: BLE001
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="max tasks to run (0 = all)")
    ap.add_argument("--models", nargs="*", default=MODELS)
    ap.add_argument("--runs", nargs="*", type=int, default=[1, 2, 3])
    args = ap.parse_args()

    questions = load_questions()
    plan = build_plan(questions, args.models, args.runs)
    done = load_done_gen_ids()
    todo = [t for t in plan if t["gen_id"] not in done]
    if args.limit:
        todo = todo[: args.limit]

    host_name = platform.node() or socket.gethostname() or "win-laptop"
    digests = {m: get_model_digest(m, host=HOST) for m in args.models}

    print(f"plan {len(plan)} | done {len(done)} | to run now {len(todo)}")
    OUT.parent.mkdir(parents=True, exist_ok=True)

    current_model = None
    written = 0
    # newline="\n": force LF on every platform so the corpus SHA-256 computed on Windows
    # equals the one the Mac checks (matches .gitattributes `*.jsonl eol=lf`).
    with OUT.open("a", encoding="utf-8", newline="\n") as out:
        for i, t in enumerate(todo, 1):
            if current_model and t["model"] != current_model:
                unload(current_model)
            current_model = t["model"]
            res = generate_sql(
                t["question"], t["model"], temperature=TEMPERATURE, seed=t["seed"],
                host=HOST, model_digest=digests.get(t["model"]),
            )
            row = {
                "gen_id": t["gen_id"], "qid": t["qid"], "model": t["model"],
                "model_digest": res.model_digest, "prompt_version": res.prompt_version,
                "run": t["run"], "temperature": TEMPERATURE, "seed": t["seed"],
                "sql": res.sql, "raw_response": res.raw_response, "gen_ms": res.gen_ms,
                "host": host_name,
                "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            }
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
            written += 1
            flag = "OK " if res.sql else "EMPTY"
            print(f"[{i}/{len(todo)}] {t['gen_id']} {t['model']} run{t['run']} "
                  f"{res.gen_ms:>6}ms {flag} {res.sql[:50]}")
    if current_model:
        unload(current_model)

    print(f"\nwrote {written} rows -> {OUT.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
