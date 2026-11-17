"""endpoints.py - where the Windows Ollama can be reached from this Mac (demo only).

Order = preference. Configure in config/endpoints.env (git-ignored; copy the .example) or
with environment variables (they win):
    WIN_OLLAMA_TS_URL   Tailscale, works from any network   e.g. http://win-lab:11434
    WIN_OLLAMA_URL      home LAN, only on the same Wi-Fi     e.g. http://192.168.100.3:11434
The study's corpus is frozen (corpus-v1); these URLs only matter for the live demo.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "endpoints.env"
LAN_DEFAULT = "http://192.168.100.3:11434"


def endpoints() -> dict[str, str]:
    cfg = {**(dotenv_values(CONFIG) if CONFIG.exists() else {}), **os.environ}
    out: dict[str, str] = {}
    if cfg.get("WIN_OLLAMA_TS_URL"):
        out["Tailscale"] = cfg["WIN_OLLAMA_TS_URL"].rstrip("/")
    out["Home LAN"] = (cfg.get("WIN_OLLAMA_URL") or LAN_DEFAULT).rstrip("/")
    return out
