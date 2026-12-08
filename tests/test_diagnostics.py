"""Unit tests for src/diagnostics.py: every failure maps to the right layer and fix.

No network and no Docker needed: sockets, subprocess and Tailscale status are faked.
"""
from __future__ import annotations

import errno
import json
import socket

import httpx
import pytest

from src import diagnostics as dg


# ------------------------------------------------------------------ endpoint kind
@pytest.mark.parametrize("url,kind", [
    ("http://100.101.102.103:11434", "tailscale"),
    ("http://win-lab:11434", "tailscale"),
    ("http://win-lab.tail1234.ts.net:11434", "tailscale"),
    ("http://192.168.100.3:11434", "lan"),
    ("http://127.0.0.1:11434", "local"),
    ("http://localhost:11434", "local"),
])
def test_endpoint_kind(url, kind):
    assert dg.endpoint_kind(url) == kind


# ------------------------------------------------------------------ tcp probe
def _raise(exc):
    def f(*a, **k):
        raise exc
    return f


@pytest.mark.parametrize("exc,outcome", [
    (ConnectionRefusedError(), "refused"),
    (TimeoutError(), "timeout"),
    (OSError(errno.EHOSTUNREACH, "no route"), "unreachable"),
    (OSError(errno.ENETUNREACH, "net down"), "unreachable"),
    (socket.gaierror(), "dns"),
])
def test_tcp_probe_classifies(monkeypatch, exc, outcome):
    monkeypatch.setattr(socket, "create_connection", _raise(exc))
    assert dg.tcp_probe("h", 1)[0] == outcome


@pytest.mark.parametrize("outcome,needle", [
    ("refused", "nothing listens"), ("timeout", "does not answer"), ("unreachable", "No route"),
])
def test_tcp_check_messages(monkeypatch, outcome, needle):
    monkeypatch.setattr(dg, "tcp_probe", lambda *a, **k: (outcome, 1.0))
    c = dg._tcp_check("h", 11434, "lan", 1)
    assert c.failed and needle in c.summary and c.fix


# ------------------------------------------------------------------ tailscale
def _ts(state="Running", online=True, last="2026-11-17T08:00:00Z"):
    return json.dumps({"BackendState": state, "Peer": {"k": {
        "HostName": "WIN-LAB", "DNSName": "win-lab.tail1.ts.net.",
        "TailscaleIPs": ["100.64.0.2"], "Online": online, "LastSeen": last}}})


def test_tailscale_peer_online():
    assert dg.tailscale_check("win-lab", _ts()).status == "ok"
    assert dg.tailscale_check("100.64.0.2", _ts()).status == "ok"


def test_tailscale_peer_offline_says_asleep_and_last_seen():
    c = dg.tailscale_check("win-lab", _ts(online=False))
    assert c.failed and "offline" in c.summary and "2026-11-17 08:00" in c.summary
    assert "asleep" in c.detail


@pytest.mark.parametrize("state,needle", [("NeedsLogin", "sign in"), ("Stopped", "Stopped")])
def test_tailscale_local_not_running(state, needle):
    c = dg.tailscale_check("win-lab", _ts(state=state))
    assert c.failed and needle in c.summary


def test_tailscale_unknown_peer():
    assert "not a device" in dg.tailscale_check("other", _ts()).summary


# ------------------------------------------------------------------ llm chain
def test_chain_mac_offline_skips_everything(monkeypatch):
    monkeypatch.setattr(dg, "local_ip", lambda: None)
    ch = dg.diagnose_llm("http://192.168.100.3:11434", "m")
    assert ch[0].layer == "mac-network" and ch[0].failed
    assert all(c.status == "skip" for c in ch[1:])
    assert "tailscale" not in {c.layer for c in ch}      # irrelevant for a LAN endpoint


def test_chain_other_network(monkeypatch):
    monkeypatch.setattr(dg, "local_ip", lambda: "172.20.10.2")
    ch = dg.diagnose_llm("http://192.168.100.3:11434", "m")
    assert dg.first_failure(ch).layer == "route"
    assert "Tailscale" in dg.first_failure(ch).fix


def test_chain_tailscale_peer_offline(monkeypatch):
    monkeypatch.setattr(dg, "local_ip", lambda: "10.0.0.5")
    ch = dg.diagnose_llm("http://win-lab:11434", "m", tailscale_json=_ts(online=False))
    assert dg.first_failure(ch).layer == "tailscale"
    assert "route" not in {c.layer for c in ch}


def test_chain_refused_after_tailscale_ok(monkeypatch):
    monkeypatch.setattr(dg, "local_ip", lambda: "10.0.0.5")
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [object()])
    monkeypatch.setattr(dg, "tcp_probe", lambda *a, **k: ("refused", 1.0))
    ch = dg.diagnose_llm("http://win-lab:11434", "m", tailscale_json=_ts())
    f = dg.first_failure(ch)
    assert f.layer == "tcp" and "OLLAMA_HOST" in f.fix


def _ok_until_http(monkeypatch):
    monkeypatch.setattr(dg, "local_ip", lambda: "192.168.100.83")
    monkeypatch.setattr(dg, "tcp_probe", lambda *a, **k: ("ok", 1.0))


def test_chain_port_open_but_not_ollama(monkeypatch):
    _ok_until_http(monkeypatch)
    monkeypatch.setattr(httpx, "get", _raise(httpx.ReadTimeout("x")))
    assert dg.first_failure(dg.diagnose_llm("http://192.168.100.3:11434", "m")).layer == "ollama"


class _Resp:
    def __init__(self, data):
        self._d = data

    def json(self):
        return self._d


def test_chain_model_missing_and_digest(monkeypatch):
    _ok_until_http(monkeypatch)
    want = dg.expected_digests()
    model, digest = next(iter(want.items()))

    def get(url, **k):
        if url.endswith("/api/version"):
            return _Resp({"version": "0.40.16"})
        return _Resp({"models": tags})
    monkeypatch.setattr(httpx, "get", get)

    tags = []
    assert dg.first_failure(dg.diagnose_llm("http://192.168.100.3:11434", model)).layer == "model"
    tags = [{"name": model, "digest": "0" * 64}]
    assert dg.diagnose_llm("http://192.168.100.3:11434", model)[-1].status == "warn"
    tags = [{"name": model, "digest": digest}]
    ch = dg.diagnose_llm("http://192.168.100.3:11434", model)
    assert dg.first_failure(ch) is None and ch[-1].status == "ok"


# ------------------------------------------------------------------ generation errors
def _status_error(code, body):
    req = httpx.Request("POST", "http://h/api/generate")
    return httpx.HTTPStatusError("e", request=req, response=httpx.Response(code, json=body, request=req))


@pytest.mark.parametrize("exc,layer,needle", [
    (httpx.ConnectTimeout("x"), "tcp", "did not answer"),
    (httpx.ConnectError("x"), "tcp", "connect"),
    (httpx.ReadTimeout("x"), "generation", "in time"),
    (httpx.RemoteProtocolError("x"), "generation", "dropped"),
    (_status_error(404, {"error": "model not found"}), "model", "not installed"),
    (_status_error(500, {"error": "model requires more system memory"}), "generation", "memory"),
    (_status_error(500, {"error": "boom"}), "generation", "HTTP 500"),
    (RuntimeError("?"), "generation", "Unexpected"),
])
def test_explain_llm_error(exc, layer, needle):
    c = dg.explain_llm_error(exc, "m")
    assert c.layer == layer and needle in c.summary and c.fix


# ------------------------------------------------------------------ database chain
def _fake_run(outputs):
    def run(cmd, timeout=6.0):
        return outputs[cmd[1]]
    return run


@pytest.mark.parametrize("info,summary", [
    ((127, ""), "not installed"),
    ((1, "Error response from daemon: Docker Desktop is manually paused."), "paused"),
    ((1, "Cannot connect to the Docker daemon"), "not running"),
    ((124, ""), "timeout"),
])
def test_db_docker_layer(monkeypatch, info, summary):
    monkeypatch.setattr(dg, "_run", _fake_run({"info": info}))
    ch = dg.diagnose_db()
    assert ch[0].layer == "docker" and ch[0].failed and summary in ch[0].summary
    assert [c.status for c in ch[1:]] == ["skip"] * 3


@pytest.mark.parametrize("inspect,status,needle", [
    ((1, "No such object"), "fail", "does not exist"),
    ((0, "exited|"), "fail", "exited"),
    ((0, "paused|"), "fail", "paused"),
    ((0, "running|unhealthy"), "fail", "unhealthy"),
    ((0, "running|starting"), "warn", "starting"),
])
def test_db_container_layer(monkeypatch, inspect, status, needle):
    monkeypatch.setattr(dg, "_run", _fake_run({"info": (0, "29.0.0"), "inspect": inspect}))
    monkeypatch.setattr(dg, "tcp_probe", lambda *a, **k: ("ok", 1.0))
    monkeypatch.setattr(dg, "_db_login", lambda env, port: dg.Check("login", "ok", "fake"))
    c = dg.diagnose_db()[1]
    assert c.layer == "container" and c.status == status and needle in c.summary


def test_db_missing_password_never_echoes(monkeypatch):
    c = dg._db_login({"POSTGRES_DB": "lab", "EMP_USER_PASSWORD": ""}, 5432)
    assert c.failed and "password" in c.summary.lower()
