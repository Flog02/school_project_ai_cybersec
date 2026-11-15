"""verify_tools.py — Member A (Windows) environment check.

Phase W1 acceptance check. Verifies that the tools Member A needs are installed and
that the local Ollama service answers. Prints PASS/FAIL per item and exits non-zero if
any check fails, so it can gate the next phase (and be wired into `make verify-tools`).

Run:  .venv\\Scripts\\python scripts\\verify_tools.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys

OLLAMA_VERSION_URL = "http://localhost:11434/api/version"


def _run(cmd: list[str]) -> str | None:
    """Return trimmed stdout of `cmd`, or None if it is missing / fails."""
    exe = shutil.which(cmd[0])
    if exe is None:
        return None
    try:
        out = subprocess.run(
            [exe, *cmd[1:]], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return (out.stdout or out.stderr).strip()


def check_git() -> tuple[bool, str]:
    v = _run(["git", "--version"])
    return (v is not None, v or "git not found")


def check_python() -> tuple[bool, str]:
    # The interpreter running this script (should be the project .venv).
    return (True, f"python {sys.version.split()[0]} ({sys.executable})")


def check_ollama_cli() -> tuple[bool, str]:
    v = _run(["ollama", "--version"])
    return (v is not None, v or "ollama CLI not found")


def check_ollama_api() -> tuple[bool, str]:
    try:
        import httpx
    except ImportError:
        return (False, "httpx not installed in this environment")
    try:
        r = httpx.get(OLLAMA_VERSION_URL, timeout=10.0)
        r.raise_for_status()
        return (True, f"GET /api/version -> {r.json()}")
    except Exception as exc:  # noqa: BLE001 - report any connection/HTTP error
        return (False, f"Ollama API unreachable at {OLLAMA_VERSION_URL}: {exc}")


CHECKS = [
    ("git", check_git),
    ("python (.venv)", check_python),
    ("ollama CLI", check_ollama_cli),
    ("ollama API", check_ollama_api),
]


def main() -> int:
    all_ok = True
    print("verify_tools - Member A (Windows)\n" + "-" * 40)
    for name, fn in CHECKS:
        ok, detail = fn()
        all_ok &= ok
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    print("-" * 40)
    print("RESULT:", "PASS" if all_ok else "FAIL")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
