# Models (Member A / Windows)

Two distinct open-weight families, 4-bit quantized, run on CPU via Ollama, **one loaded
at a time** (`OLLAMA_MAX_LOADED_MODELS=1`). Pulled 2026-11-15. Source: ollama.com library.

| Tag | Family | Params | Quant | On-disk | License |
|-----|--------|--------|-------|---------|---------|
| `qwen2.5-coder:1.5b` | Qwen2.5-Coder | 1.5B | Q4_K_M | 0.92 GB | Apache License 2.0 |
| `llama3.2:3b` | Llama 3.2 | 3.2B | Q4_K_M | 1.88 GB | Llama 3.2 Community License |

## Exact digests (from `GET /api/tags`) — pin for `verify-models`
```
qwen2.5-coder:1.5b   sha256:d7372fd828518a4d38b1eb196c673c31a85f2ed302b3d1e406c4c2d1b64a0668
llama3.2:3b          sha256:a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72
```
Ollama short IDs: `qwen2.5-coder:1.5b` = `d7372fd82851`, `llama3.2:3b` = `a80c4f17acd5`.

## Why these two
- **Qwen2.5-Coder 1.5B** — code-specialized; strong Text-to-SQL for its size; permissive
  Apache 2.0.
- **Llama 3.2 3B** — general-purpose contrast; larger but still fits 8 GB on CPU.
- Different families satisfy the plan's "2 DIFFERENT model families" requirement and the
  `verify-models` check (2 tags, distinct digests).

## Smoke test (sanity, not the benchmark)
`qwen2.5-coder:1.5b`, temp 0.1, prompt "count all rows in orders":
→ `SELECT COUNT(*) FROM orders;` in **7.46 s** (CPU). Full timing is Phase W3
(`scripts/bench_models.py` → `results/raw/bench_windows.csv`).

## Licenses
- Apache 2.0: permissive, research use unrestricted.
- Llama 3.2 Community License: permits research use; attribution/usage terms apply. Full
  text shown via `ollama show llama3.2:3b --license`. To be cited in the paper.
