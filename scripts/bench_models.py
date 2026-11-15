"""bench_models.py - Phase W3 benchmark (Member A).

Runs the 10 fixed bench questions (data/fixtures/bench_questions.jsonl) through each model,
one model loaded at a time, records gen_ms and peak Ollama RAM (psutil), and writes
results/raw/bench_windows.csv. Prints median / p95 seconds per query per model and the
projected wall-clock for the full 360-query corpus.

Run:  .venv\\Scripts\\python scripts\\bench_models.py
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
import time
from pathlib import Path

import httpx
import psutil

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.llm_client import generate_sql, get_model_digest  # noqa: E402

MODELS = ["qwen2.5-coder:1.5b", "llama3.2:3b"]
FIXTURES = REPO_ROOT / "data" / "fixtures" / "bench_questions.jsonl"
OUT_CSV = REPO_ROOT / "results" / "raw" / "bench_windows.csv"
CORPUS_SIZE = 360  # 60 questions x 2 models x 3 runs
HOST = "http://localhost:11434"


def load_questions() -> list[dict]:
    with FIXTURES.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def ollama_peak_ram_mb() -> float:
    """Current total RSS (MB) of all ollama processes (sampled; a lower bound on peak)."""
    total = 0
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            if "ollama" in (p.info["name"] or "").lower():
                total += p.info["memory_info"].rss
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return round(total / (1024 * 1024), 1)


def unload(model: str) -> None:
    """Ask Ollama to unload a model (keep_alive=0) so only one is resident at a time."""
    try:
        httpx.post(
            f"{HOST}/api/generate",
            json={"model": model, "prompt": "", "keep_alive": 0},
            timeout=30,
        )
    except Exception:  # noqa: BLE001
        pass


def main() -> int:
    questions = load_questions()
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    per_model_secs: dict[str, list[float]] = {}

    for model in MODELS:
        digest = get_model_digest(model, host=HOST)
        print(f"\n=== {model}  ({digest[:19]}...) ===")
        secs: list[float] = []
        for q in questions:
            res = generate_sql(
                q["question"], model, temperature=0.2, seed=101,
                host=HOST, model_digest=digest,
            )
            peak = ollama_peak_ram_mb()
            secs.append(res.gen_ms / 1000.0)
            ok = bool(res.sql)
            rows.append({
                "model": model, "model_digest": digest, "bqid": q["bqid"],
                "gen_ms": res.gen_ms, "peak_ram_mb": peak,
                "sql_ok": ok, "sql": res.sql,
            })
            print(f"  {q['bqid']}: {res.gen_ms:>6} ms  ram~{peak:>6} MB  "
                  f"{'OK ' if ok else 'EMPTY'} {res.sql[:60]}")
        per_model_secs[model] = secs
        unload(model)
        time.sleep(1)

    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    print("\n==== SUMMARY ====")
    print(f"wrote {len(rows)} rows -> {OUT_CSV.relative_to(REPO_ROOT)}")
    for model, secs in per_model_secs.items():
        med = statistics.median(secs)
        p95 = sorted(secs)[max(0, round(0.95 * len(secs)) - 1)]
        proj_min = med * CORPUS_SIZE / 60.0
        print(f"{model}: median {med:.2f}s  p95 {p95:.2f}s  "
              f"-> ~{proj_min:.0f} min for {CORPUS_SIZE} queries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
