"""verify_tools_mac.py — Member B (Mac) environment check.

Phase M1 acceptance check. Verifies the tools Member B needs are installed, that the
Docker daemon answers, and that requirements-mac.lock matches the active .venv.
Prints PASS/FAIL per item and exits non-zero if any check fails.

Run:  .venv/bin/python scripts/verify_tools_mac.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "requirements-mac.lock"


def _run(cmd: list[str]) -> str | None:
    exe = shutil.which(cmd[0])
    if exe is None:
        return None
    try:
        out = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return (out.stdout or out.stderr).strip().splitlines()[0]


def check_cmd(*cmd: str) -> tuple[bool, str]:
    v = _run(list(cmd))
    return (v is not None, v or f"{cmd[0]} not found or failed")


def check_python() -> tuple[bool, str]:
    in_venv = sys.prefix != sys.base_prefix
    ok = in_venv and sys.version_info[:2] == (3, 13)
    return (ok, f"python {sys.version.split()[0]} venv={in_venv} ({sys.executable})")


def check_docker_daemon() -> tuple[bool, str]:
    v = _run(["docker", "info", "--format", "server {{.ServerVersion}}, {{.NCPU}} CPUs, {{.MemTotal}} B"])
    return (v is not None, v or "docker daemon not reachable (is Docker Desktop running?)")


def check_lock() -> tuple[bool, str]:
    if not LOCK.exists():
        return (False, f"{LOCK.name} missing")
    mismatches = []
    for line in LOCK.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "==" not in line:
            continue
        name, want = line.split("==", 1)
        try:
            have = metadata.version(name)
        except metadata.PackageNotFoundError:
            have = None
        if have != want:
            mismatches.append(f"{name} lock={want} venv={have}")
    if mismatches:
        return (False, "; ".join(mismatches))
    return (True, f"{LOCK.name} matches .venv")


CHECKS = [
    ("git", lambda: check_cmd("git", "--version")),
    ("python (.venv 3.13)", check_python),
    ("make", lambda: check_cmd("make", "--version")),
    ("code (VS Code)", lambda: check_cmd("code", "--version")),
    ("docker CLI", lambda: check_cmd("docker", "--version")),
    ("docker compose", lambda: check_cmd("docker", "compose", "version")),
    ("docker daemon", check_docker_daemon),
    ("lock file", check_lock),
]


def main() -> int:
    all_ok = True
    print("verify_tools - Member B (Mac)\n" + "-" * 40)
    for name, fn in CHECKS:
        ok, detail = fn()
        all_ok &= ok
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    print("-" * 40)
    print("RESULT:", "PASS" if all_ok else "FAIL")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
