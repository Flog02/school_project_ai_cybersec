"""diagnostics.py - layered connectivity diagnostics for the demo (Mac side).

When something does not work, say WHICH layer failed and WHAT to do, instead of a stack
trace. Two chains are checked bottom-up; the first failing layer stops the chain (the
layers above it are reported as "skipped", because their result would be meaningless).

  Database chain (this Mac):
    docker      Docker Desktop running / paused / not running
    container   ai-sql-guard-db exists, running, healthy
    port        127.0.0.1:5432 accepts TCP
    login       a least-privilege login can authenticate (password never shown)

  Assistant chain (Mac → Windows Ollama):
    mac-network this Mac has a network route at all
    tailscale   (Tailscale endpoints only) VPN up, Windows peer online / last seen
    route       (LAN endpoints only) the Mac is on the same subnet as the Windows IP
    dns         the host name resolves
    tcp         port 11434 answers (refused / timeout / unreachable are distinguished)
    ollama      /api/version answers with JSON (it really is Ollama)
    model       the approved model is installed with the pinned digest (docs/models.md)

Generation errors (after a successful chain) are explained by explain_llm_error().

CLI:  python -m src.diagnostics [--url http://host:11434] [--model qwen2.5-coder:1.5b]
"""
from __future__ import annotations

import argparse
import errno
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import httpx

ROOT = Path(__file__).resolve().parents[1]
CONTAINER = "ai-sql-guard-db"
TAILSCALE_NET = ipaddress.ip_network("100.64.0.0/10")
TAILSCALE_APP = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"

OK, WARN, FAIL, SKIP = "ok", "warn", "fail", "skip"


@dataclass
class Check:
    layer: str
    status: str          # ok | warn | fail | skip
    summary: str
    detail: str = ""
    fix: str = ""

    @property
    def failed(self) -> bool:
        return self.status == FAIL


def first_failure(checks: list[Check]) -> Check | None:
    return next((c for c in checks if c.failed), None)


def _skip_rest(checks: list[Check], layers: list[str]) -> list[Check]:
    done = {c.layer for c in checks}
    return checks + [Check(l, SKIP, "Not checked (a lower layer failed)") for l in layers
                     if l not in done]


def _run(cmd: list[str], timeout: float = 6.0) -> tuple[int, str]:
    """Run a local command; (returncode, stdout+stderr). 127 if missing, 124 on timeout."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except FileNotFoundError:
        return 127, ""
    except subprocess.TimeoutExpired:
        return 124, ""


# ======================================================================= TCP helper
def tcp_probe(host: str, port: int, timeout: float = 3.0) -> tuple[str, float]:
    """-> (outcome, ms); outcome in ok | refused | timeout | unreachable | dns | error:<x>."""
    t0 = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            outcome = "ok"
    except socket.gaierror:
        outcome = "dns"
    except ConnectionRefusedError:
        outcome = "refused"
    except (TimeoutError, socket.timeout):
        outcome = "timeout"
    except OSError as e:
        if e.errno in (errno.EHOSTUNREACH, errno.ENETUNREACH, errno.EHOSTDOWN):
            outcome = "unreachable"
        else:
            outcome = f"error:{e.errno}"
    return outcome, (time.perf_counter() - t0) * 1000.0


def local_ip() -> str | None:
    """This Mac's outbound IPv4 (no packet is sent: UDP connect only selects a route)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))      # TEST-NET-1: never actually contacted
        ip = s.getsockname()[0]
        return None if ip.startswith("127.") or ip == "0.0.0.0" else ip
    except OSError:
        return None
    finally:
        s.close()


# ================================================================== database chain
DB_LAYERS = ["docker", "container", "port", "login"]


def diagnose_db(env: dict | None = None, port: int = 5432) -> list[Check]:
    checks: list[Check] = []

    rc, out = _run(["docker", "info", "--format", "{{.ServerVersion}}"])
    if rc == 127:
        checks.append(Check("docker", FAIL, "Docker is not installed or not on PATH",
                            fix="Install/start Docker Desktop (docs/setup-mac.md)."))
    elif "manually paused" in out.lower():
        checks.append(Check("docker", FAIL, "Docker Desktop is paused",
                            detail="The database container is frozen while Docker is paused.",
                            fix="Docker menu-bar whale → Resume (or Docker Dashboard → Resume)."))
    elif rc == 124:
        checks.append(Check("docker", FAIL, "Docker does not answer (timeout)",
                            fix="Docker Desktop may be starting or stuck: wait 30 s, then restart it."))
    elif rc != 0:
        checks.append(Check("docker", FAIL, "Docker Desktop is not running",
                            detail=out.splitlines()[0][:160] if out else "",
                            fix="Open Docker Desktop and wait until it says 'Engine running'."))
    else:
        checks.append(Check("docker", OK, f"Docker engine {out.splitlines()[0]}"))
    if checks[-1].failed:
        return _skip_rest(checks, DB_LAYERS)

    rc, out = _run(["docker", "inspect", "-f",
                    "{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}", CONTAINER])
    if rc != 0:
        checks.append(Check("container", FAIL, f"Container {CONTAINER} does not exist",
                            fix="make db-up   (creates it; the data volume is kept if it exists)"))
    else:
        state, _, health = out.strip().partition("|")
        if state == "running" and health in ("", "healthy"):
            checks.append(Check("container", OK, f"{CONTAINER} running" + (", healthy" if health else "")))
        elif state == "running" and health == "starting":
            checks.append(Check("container", WARN, "Container is starting (health check pending)",
                                fix="Wait ~10 s and re-check."))
        elif state == "running":
            checks.append(Check("container", FAIL, f"Container is {health}",
                                fix="make db-ps ; docker compose -f infra/compose.yaml logs db"))
        elif state == "paused":
            checks.append(Check("container", FAIL, "Container is paused",
                                fix=f"docker unpause {CONTAINER}"))
        else:
            checks.append(Check("container", FAIL, f"Container is {state}",
                                fix="make db-up"))
    if checks[-1].failed:
        return _skip_rest(checks, DB_LAYERS)

    outcome, ms = tcp_probe("127.0.0.1", port, timeout=2)
    if outcome != "ok":
        checks.append(Check("port", FAIL, f"127.0.0.1:{port} {outcome}",
                            fix="Check the port mapping in infra/compose.yaml and that no other "
                                "PostgreSQL uses 5432 (lsof -iTCP:5432)."))
        return _skip_rest(checks, DB_LAYERS)
    checks.append(Check("port", OK, f"127.0.0.1:{port} open ({ms:.0f} ms)"))

    checks.append(_db_login(env, port))
    return checks


def _db_login(env: dict | None, port: int) -> Check:
    import psycopg
    from dotenv import dotenv_values
    env = env if env is not None else {**dotenv_values(ROOT / "infra" / ".env"), **os.environ}
    if not (ROOT / "infra" / ".env").exists() and "EMP_USER_PASSWORD" not in env:
        return Check("login", FAIL, "infra/.env is missing",
                     fix="Copy infra/.env.example to infra/.env (see docs/setup-mac.md).")
    pw = env.get("EMP_USER_PASSWORD")
    if not pw:
        return Check("login", FAIL, "No password for emp_user in infra/.env",
                     fix="Restore infra/.env (passwords are never shown here).")
    try:
        with psycopg.connect(host="127.0.0.1", port=port, dbname=env.get("POSTGRES_DB", "lab"),
                             user="emp_user", password=pw, connect_timeout=3) as c:
            c.execute("SELECT 1")
        return Check("login", OK, "Least-privilege login emp_user works")
    except psycopg.OperationalError as e:
        msg = str(e).lower()
        if "password authentication failed" in msg:
            return Check("login", FAIL, "Password rejected for emp_user",
                         detail="infra/.env does not match the database (password not shown).",
                         fix="Rebuild roles: make db-rebuild CONFIRM=yes (asks before deleting data).")
        if "does not exist" in msg:
            return Check("login", FAIL, "Database or role does not exist",
                         fix="make db-rebuild CONFIRM=yes")
        if "timeout" in msg:
            return Check("login", FAIL, "Login timed out",
                         detail="The port answers but PostgreSQL does not (Docker paused or overloaded).",
                         fix="Resume Docker Desktop; then make db-ps.")
        return Check("login", FAIL, "Cannot log in", detail=str(e).splitlines()[0][:160])


# ================================================================= assistant chain
LLM_LAYERS = ["mac-network", "tailscale", "route", "dns", "tcp", "ollama", "model"]


def endpoint_kind(url: str) -> str:
    """'tailscale' for 100.64/10 IPs and *.ts.net names, 'local' for loopback, else 'lan'."""
    host = urlparse(url).hostname or ""
    if host == "localhost":
        return "local"
    if host.endswith(".ts.net"):
        return "tailscale"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return "lan" if "." in host else "tailscale"   # bare names = Tailscale MagicDNS
    if ip.is_loopback:
        return "local"
    return "tailscale" if ip in TAILSCALE_NET else "lan"


def _tailscale_cli() -> str | None:
    return shutil.which("tailscale") or (TAILSCALE_APP if Path(TAILSCALE_APP).exists() else None)


def tailscale_check(peer_host: str, status_json: str | None = None) -> Check:
    """Is the VPN up on this Mac, and is the Windows peer online (and when was it seen)?"""
    if status_json is None:
        cli = _tailscale_cli()
        if not cli:
            return Check("tailscale", FAIL, "Tailscale is not installed on this Mac",
                         fix="Install Tailscale and sign in (docs/remote-access.md, step 1).")
        rc, status_json = _run([cli, "status", "--json"])
        if rc != 0 and not status_json.startswith("{"):
            return Check("tailscale", FAIL, "Tailscale is not running on this Mac",
                         fix="Open the Tailscale app and click Connect.")
    try:
        st = json.loads(status_json)
    except json.JSONDecodeError:
        return Check("tailscale", WARN, "Could not read Tailscale status")
    state = st.get("BackendState", "")
    if state == "NeedsLogin":
        return Check("tailscale", FAIL, "Tailscale needs you to sign in on this Mac",
                     fix="Tailscale menu → Log in.")
    if state != "Running":
        return Check("tailscale", FAIL, f"Tailscale is {state or 'not running'} on this Mac",
                     fix="Tailscale menu → Connect.")
    want = peer_host.lower().rstrip(".")
    for peer in (st.get("Peer") or {}).values():
        names = {peer.get("HostName", "").lower(), peer.get("DNSName", "").lower().rstrip("."),
                 peer.get("DNSName", "").lower().split(".")[0], *peer.get("TailscaleIPs", [])}
        if want in names:
            name = peer.get("HostName") or want
            if peer.get("Online"):
                return Check("tailscale", OK, f"VPN up; {name} is online")
            seen = (peer.get("LastSeen") or "")[:16].replace("T", " ")
            return Check("tailscale", FAIL, f"{name} is offline in Tailscale" + (f" (last seen {seen} UTC)" if seen else ""),
                         detail="The Windows laptop is switched off, asleep, has no internet, or "
                                "Tailscale is stopped on it.",
                         fix="Wake/switch on the Windows laptop, check its internet, and that "
                             "Tailscale shows Connected there. Prevent sleep: docs/remote-access.md, step 4.")
    return Check("tailscale", FAIL, f"'{peer_host}' is not a device in your tailnet",
                 fix="Check the name/IP in the URL against `tailscale status` "
                     "(or the Tailscale admin console).")


def _same_subnet(a: str, b: str, prefix: int = 24) -> bool:
    try:
        net = ipaddress.ip_network(f"{a}/{prefix}", strict=False)
        return ipaddress.ip_address(b) in net
    except ValueError:
        return True   # host names: cannot tell, do not block


def _tcp_check(host: str, port: int, kind: str, timeout: float) -> Check:
    outcome, ms = tcp_probe(host, port, timeout)
    if outcome == "ok":
        return Check("tcp", OK, f"{host}:{port} open ({ms:.0f} ms)")
    if outcome == "refused":
        return Check("tcp", FAIL, f"Windows is up but nothing listens on port {port}",
                     detail="Connection refused: the host answered, so it is on and reachable.",
                     fix="On Windows: start Ollama (Start menu → Ollama). Check OLLAMA_HOST is "
                         "0.0.0.0:11434, not 127.0.0.1 (docs/remote-access.md, troubleshooting).")
    if outcome == "unreachable":
        return Check("tcp", FAIL, f"No route to {host}",
                     fix="You are probably on a different network than the Windows laptop: "
                         "use the Tailscale endpoint.")
    if outcome == "dns":
        return Check("tcp", FAIL, f"Cannot resolve {host}")
    detail = ("Timed out: the laptop is off or asleep, or the Windows firewall drops this Mac "
              "(rule scoped to a different IP).")
    fix = ("Wake the Windows laptop. If it is on: check the firewall rule's RemoteAddress equals "
           "this Mac's " + ("Tailscale IP (tailscale ip -4)." if kind == "tailscale" else "LAN IP."))
    return Check("tcp", FAIL, f"{host}:{port} does not answer ({outcome})", detail=detail, fix=fix)


def expected_digests() -> dict[str, str]:
    text = (ROOT / "docs" / "models.md").read_text(encoding="utf-8")
    return dict(re.findall(r"^(\S+:\S+)\s+sha256:([0-9a-f]{64})\s*$", text, flags=re.M))


def diagnose_llm(url: str, model: str | None = None, timeout: float = 3.0,
                 tailscale_json: str | None = None) -> list[Check]:
    p = urlparse(url)
    host, port = p.hostname or "", p.port or 11434
    kind = endpoint_kind(url)
    layers = [l for l in LLM_LAYERS
              if not (l == "tailscale" and kind != "tailscale")
              and not (l == "route" and kind != "lan")
              and not (l == "mac-network" and kind == "local")]
    checks: list[Check] = []

    ip = local_ip()
    if kind != "local":
        if ip is None:
            checks.append(Check("mac-network", FAIL, "This Mac has no network connection",
                                fix="Connect to Wi-Fi / Ethernet / hotspot, then re-check."))
            return _skip_rest(checks, layers)
        checks.append(Check("mac-network", OK, f"This Mac is online ({ip})"))

    if kind == "tailscale":
        checks.append(tailscale_check(host, tailscale_json))
        if checks[-1].failed:
            return _skip_rest(checks, layers)
    elif kind == "lan" and ip:
        try:
            ipaddress.ip_address(host)
            if not _same_subnet(ip, host):
                checks.append(Check("route", FAIL,
                                    f"This Mac ({ip}) is not on the Windows laptop's network ({host})",
                                    detail="A LAN address only works when both machines are on the same Wi-Fi.",
                                    fix="Switch to the Tailscale endpoint (works from any network), "
                                        "or join the same Wi-Fi as the Windows laptop."))
                return _skip_rest(checks, layers)
            checks.append(Check("route", OK, "Same local network as Windows"))
        except ValueError:
            pass

    try:
        socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        checks.append(Check("dns", OK, f"{host} resolves"))
    except socket.gaierror:
        checks.append(Check("dns", FAIL, f"Cannot resolve '{host}'",
                            fix="Check the spelling. For Tailscale names enable MagicDNS, or use "
                                "the 100.x address from `tailscale status`."))
        return _skip_rest(checks, layers)

    checks.append(_tcp_check(host, port, kind, timeout))
    if checks[-1].failed:
        return _skip_rest(checks, layers)

    base = f"{p.scheme or 'http'}://{p.netloc}"
    try:
        r = httpx.get(f"{base}/api/version", timeout=5)
        version = r.json().get("version", "?")
        checks.append(Check("ollama", OK, f"Ollama {version} answers"))
    except (httpx.HTTPError, ValueError) as e:
        checks.append(Check("ollama", FAIL, "Port is open but it is not answering like Ollama",
                            detail=type(e).__name__,
                            fix="Restart Ollama on Windows; check the URL/port."))
        return _skip_rest(checks, layers)

    if model:
        try:
            have = {m["name"]: m.get("digest", "") for m in
                    httpx.get(f"{base}/api/tags", timeout=5).json().get("models", [])}
        except (httpx.HTTPError, ValueError):
            have = {}
        want = expected_digests().get(model)
        if model not in have:
            checks.append(Check("model", FAIL, f"{model} is not installed on Windows",
                                fix="Do NOT re-pull silently: the digest is pinned. Check "
                                    "`ollama list` on Windows and docs/models.md."))
        elif want and have[model] != want:
            checks.append(Check("model", WARN, f"{model} digest differs from docs/models.md",
                                detail="Results generated now are not comparable with corpus-v1."))
        else:
            checks.append(Check("model", OK, f"{model} installed, digest pinned"))
    else:
        checks.append(Check("model", SKIP, "No model selected"))
    return checks


def explain_llm_error(exc: BaseException, model: str) -> Check:
    """Turn a generate_sql() exception into a layer + plain-language fix."""
    if isinstance(exc, httpx.ConnectTimeout):
        return Check("tcp", FAIL, "The Windows laptop did not answer",
                     fix="Run the diagnostics below to see which layer is down.")
    if isinstance(exc, httpx.ConnectError):
        return Check("tcp", FAIL, "Could not connect to Ollama",
                     fix="Run the diagnostics below to see which layer is down.")
    if isinstance(exc, httpx.ReadTimeout):
        return Check("generation", FAIL, f"{model} did not finish in time",
                     detail="The connection works, but the model is still loading or the CPU "
                            "is busy (first request after idle can take 10-30 s).",
                     fix="Press Ask again; if it repeats, close other apps on Windows.")
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        try:
            msg = exc.response.json().get("error", "")
        except ValueError:
            msg = exc.response.text[:160]
        if code == 404:
            return Check("model", FAIL, f"{model} is not installed on Windows", detail=msg,
                         fix="Check `ollama list` on Windows (do not re-pull: digest pinned).")
        if "memory" in msg.lower():
            return Check("generation", FAIL, "Windows does not have enough free memory", detail=msg,
                         fix="Close other apps on Windows, or use the smaller qwen2.5-coder:1.5b.")
        return Check("generation", FAIL, f"Ollama returned HTTP {code}", detail=msg,
                     fix="Retry; if it repeats, restart Ollama on Windows.")
    if isinstance(exc, (httpx.RemoteProtocolError, httpx.ReadError)):
        return Check("generation", FAIL, "The connection dropped during generation",
                     detail="Windows went to sleep, lost network, or Ollama restarted.",
                     fix="Run the diagnostics below, then ask again.")
    return Check("generation", FAIL, f"Unexpected error: {type(exc).__name__}",
                 detail=str(exc)[:160], fix="Run the diagnostics below.")


# ============================================================================== CLI
def _print(title: str, checks: list[Check]) -> None:
    print(f"\n{title}\n" + "-" * 60)
    for c in checks:
        print(f"[{c.status.upper():4}] {c.layer:<12} {c.summary}")
        if c.detail:
            print(f"{'':19}{c.detail}")
        if c.fix and c.status != OK:
            print(f"{'':19}→ {c.fix}")


def main(argv: list[str] | None = None) -> int:
    from src.endpoints import endpoints
    ap = argparse.ArgumentParser(description="Layered diagnostics: database + Windows LLM.")
    ap.add_argument("--url", help="Ollama URL (default: every configured endpoint)")
    ap.add_argument("--model", default="qwen2.5-coder:1.5b")
    args = ap.parse_args(argv)
    db = diagnose_db()
    _print("Database (this Mac)", db)
    bad = first_failure(db) is not None
    urls = {"custom": args.url} if args.url else endpoints()
    for name, url in urls.items():
        llm = diagnose_llm(url, args.model)
        _print(f"Assistant via {name}: {url}", llm)
        bad |= first_failure(llm) is not None
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
