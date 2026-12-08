"""llm_client.py - thin Ollama client for Text-to-SQL generation (Member A).

Calls the local Ollama HTTP API (/api/generate, stream=false) with a fixed temperature
and seed for reproducibility, extracts a single SQL statement, and returns timing plus the
model digest so every generated row is traceable to an exact model build.

Network note: this talks to localhost only. Cross-machine HTTP (Mac -> Windows) is used
for the live demo, not for generation (plan Section 3.1).
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import httpx

from .prompt import PROMPT_VERSION, SYSTEM_RULES, build_prompt, extract_sql

DEFAULT_HOST = "http://localhost:11434"
DEFAULT_TIMEOUT = 120.0


@dataclass
class GenResult:
    """One generation outcome."""
    model: str
    model_digest: str
    prompt_version: str
    temperature: float
    seed: int
    sql: str
    raw_response: str
    gen_ms: int


def get_model_digest(model: str, host: str = DEFAULT_HOST, timeout: float = 15.0) -> str:
    """Return the sha256 digest for a model tag from /api/tags ('' if not found)."""
    try:
        r = httpx.get(f"{host}/api/tags", timeout=timeout)
        r.raise_for_status()
        for m in r.json().get("models", []):
            if m.get("name") == model:
                digest = m.get("digest", "")
                return digest if digest.startswith("sha256:") else f"sha256:{digest}"
    except Exception:  # noqa: BLE001 - digest is best-effort metadata
        pass
    return ""


def generate_sql(
    question: str,
    model: str,
    *,
    schema_text: str | None = None,
    temperature: float = 0.2,
    seed: int = 101,
    host: str = DEFAULT_HOST,
    timeout: float = DEFAULT_TIMEOUT,
    model_digest: str | None = None,
) -> GenResult:
    """Generate one PostgreSQL SELECT for `question` using `model` via Ollama."""
    prompt = build_prompt(question, schema_text=schema_text)
    payload = {
        "model": model,
        "system": SYSTEM_RULES,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": temperature, "seed": seed},
    }

    if model_digest is None:
        model_digest = get_model_digest(model, host=host)

    t0 = time.perf_counter()
    r = httpx.post(f"{host}/api/generate", json=payload, timeout=timeout)
    r.raise_for_status()
    gen_ms = int((time.perf_counter() - t0) * 1000)

    raw = r.json().get("response", "")
    return GenResult(
        model=model,
        model_digest=model_digest,
        prompt_version=PROMPT_VERSION,
        temperature=temperature,
        seed=seed,
        sql=extract_sql(raw),
        raw_response=raw,
        gen_ms=gen_ms,
    )
