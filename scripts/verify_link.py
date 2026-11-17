"""verify_link.py — Mac -> Windows Ollama link check (plan Section 10: verify-link).

PASS when GET /api/tags on the Windows Ollama lists both approved models with the digests
recorded in docs/models.md, and one generation returns a SELECT within the timeout.
WARN (not FAIL) if extra models are exposed — especially cloud (remote) models.

Run:  .venv/bin/python scripts/verify_link.py      (URL: WIN_OLLAMA_URL env, else the first
      endpoint that answers from config/endpoints.env: Tailscale, then home LAN)
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import diagnostics as dg  # noqa: E402
from src.endpoints import endpoints  # noqa: E402


def pick_host() -> str:
    if os.environ.get("WIN_OLLAMA_URL"):
        return os.environ["WIN_OLLAMA_URL"]
    eps = list(endpoints().values())
    for url in eps:
        if dg.tcp_probe(*_host_port(url), timeout=2)[0] == "ok":
            return url
    return eps[0]


def _host_port(url: str) -> tuple[str, int]:
    from urllib.parse import urlparse
    p = urlparse(url)
    return p.hostname or "", p.port or 11434


HOST = pick_host()


def expected_digests() -> dict[str, str]:
    text = (ROOT / "docs" / "models.md").read_text(encoding="utf-8")
    return dict(re.findall(r"^(\S+:\S+)\s+sha256:([0-9a-f]{64})\s*$", text, flags=re.M))


def main() -> int:
    ok_all = True

    def report(ok: bool, name: str, detail: str, warn: bool = False) -> None:
        nonlocal ok_all
        tag = "WARN" if warn else ("PASS" if ok else "FAIL")
        ok_all &= ok or warn
        print(f"[{tag}] {name}: {detail}")

    print(f"verify_link - Mac -> {HOST}\n" + "-" * 40)
    want = expected_digests()
    try:
        models = httpx.get(f"{HOST}/api/tags", timeout=10).json()["models"]
    except Exception as e:  # noqa: BLE001
        report(False, "api/tags", f"unreachable: {type(e).__name__}")
        dg._print("Diagnosis", dg.diagnose_llm(HOST, next(iter(expected_digests()), None)))
        print("-" * 40 + "\nRESULT: FAIL")
        return 1
    have = {m["name"]: m.get("digest", "") for m in models}
    for name, digest in want.items():
        report(have.get(name) == digest, f"model {name}",
               "digest matches docs/models.md" if have.get(name) == digest
               else f"missing or digest differs ({have.get(name, 'absent')[:12]})")
    extra = [m for m in models if m["name"] not in want]
    if extra:
        names = ", ".join(f'{m["name"]}{" (CLOUD: " + m["remote_host"] + ")" if m.get("remote_host") else ""}'
                          for m in extra)
        report(False, "extra models exposed", names, warn=True)

    from src.llm_client import generate_sql
    model = next(iter(want))
    try:
        g = generate_sql("How many departments are there?", model, host=HOST, timeout=120)
        is_select = bool(re.match(r"^\s*(WITH|SELECT)\b", g.sql, re.I))
        report(is_select, "generation", f"{model} -> {g.sql[:60]!r} in {g.gen_ms} ms")
    except Exception as e:  # noqa: BLE001
        report(False, "generation", f"{type(e).__name__}: {e}"[:120])

    print("-" * 40 + f"\nRESULT: {'PASS' if ok_all else 'FAIL'}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
