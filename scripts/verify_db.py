"""verify_db.py — Member B (Mac) database check (plan Section 10: verify-db).

PASS when: the db container is healthy, the image is pinned by digest, TCP 5432 listens
on 127.0.0.1 only, and a SCRAM password login over TCP works. Secrets are read from
infra/.env and never printed.

Run:  .venv/bin/python scripts/verify_db.py
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / "infra" / ".env"
CONTAINER = "ai-sql-guard-db"


def _out(cmd: list[str]) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    return r.stdout.strip() if r.returncode == 0 else ""


def check_health() -> tuple[bool, str]:
    s = _out(["docker", "inspect", "-f", "{{.State.Health.Status}}", CONTAINER])
    return (s == "healthy", f"health={s or 'container not found'}")


def check_pinned() -> tuple[bool, str]:
    img = _out(["docker", "inspect", "-f", "{{.Config.Image}}", CONTAINER])
    return ("@sha256:" in img, img or "no image")


def check_bind() -> tuple[bool, str]:
    out = _out(["lsof", "-nP", "-iTCP:5432", "-sTCP:LISTEN"])
    addrs = sorted({line.split()[-2] for line in out.splitlines()[1:]})
    ok = bool(addrs) and all(a.startswith("127.0.0.1:") for a in addrs)
    return (ok, f"listening on {addrs or 'nothing'}")


def check_login() -> tuple[bool, str]:
    import psycopg

    env = dotenv_values(ENV)
    try:
        with psycopg.connect(
            host="127.0.0.1", port=5432, dbname=env.get("POSTGRES_DB", "lab"),
            user=env["POSTGRES_SUPERUSER"], password=env["POSTGRES_SUPERUSER_PASSWORD"],
            connect_timeout=5,
        ) as conn:
            ver = conn.execute("SHOW server_version").fetchone()[0]
        return (True, f"TCP login OK, server_version {ver}")
    except Exception as exc:  # noqa: BLE001
        return (False, f"login failed: {type(exc).__name__}")


CHECKS = [
    ("container healthy", check_health),
    ("image pinned by digest", check_pinned),
    ("5432 bound to 127.0.0.1 only", check_bind),
    ("password login (TCP)", check_login),
]


def main() -> int:
    all_ok = True
    print("verify_db - Member B (Mac)\n" + "-" * 40)
    for name, fn in CHECKS:
        ok, detail = fn()
        all_ok &= ok
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
    print("-" * 40)
    print("RESULT:", "PASS" if all_ok else "FAIL")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
