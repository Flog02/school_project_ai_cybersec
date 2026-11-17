# Windows setup — Member A (AI & Data)

Machine role: **Member A**. Owns Ollama + 2 local models, prompt template, question
set, generation runner, generated-query corpus. **No Docker, no PostgreSQL, no DB
credentials on this machine.**

---

## W0 — Inspection report (read-only, nothing changed)

Collected: 2026-11-15 · Windows PowerShell on the cloned repo.

### Hardware
| Item | Value |
|------|-------|
| OS | Microsoft Windows 11 Home, 10.0.26200 (build 26200), 64-bit |
| CPU | 11th Gen Intel Core i5-1135G7 @ 2.40 GHz — 4 cores / 8 threads |
| RAM | 7.79 GB total (≈ 8 GB), 1.74 GB free at inspection |
| GPU | Intel Iris Xe Graphics (integrated) — **CPU inference only** |
| Disk C: | 149.66 GB free (326 GB used) |

Verdict: matches the plan's 8 GB / integrated-GPU profile. Use 1.5B–3B, 4-bit
quantized models, **one loaded at a time** (`OLLAMA_MAX_LOADED_MODELS=1`). Close other
apps during generation. Disk is ample for two models (~2–4 GB total).

### Tools
| Tool | Status | Version / Path |
|------|--------|----------------|
| git | ✅ installed | 2.49.0.windows.1 |
| python | ⚠️ 3.13.1 | plan pins **3.12** — see decision below |
| VS Code (`code`) | ✅ installed | 1.103.2 |
| winget | ✅ installed | v1.29.380 |
| **Ollama** | ❌ **missing** | → install in W1 |
| docker | ❌ absent | correct — must NOT be installed here |
| make | ❌ absent | optional on Windows (use Git Bash or skip) |

### Network / firewall
| Item | Value |
|------|-------|
| Wi-Fi SSID | Vodafone-5G-8TWv 2 |
| Network profile | ⚠️ **Public** (plan's W4 LAN rule needs **Private**) |
| Active IPv4 (WIN_IP) | `192.168.100.3` (DHCP) |
| Firewall profiles | Domain / Private / Public all **enabled** ✅ |
| TCP 11434 (Ollama) | free (not in use) ✅ |
| `OLLAMA_MAX_LOADED_MODELS` | not set → W1 sets to `1` |
| `OLLAMA_HOST` | not set → W4 sets to `0.0.0.0:11434` (approval required) |
| Mac reachable (`MAC_IP`) | ⏳ pending — Member B must share the Mac's LAN IP |

### Open decisions (need your input before W1)
1. **Python version.** Installed is **3.13.1**; the plan pins **3.12**. Member A's
   deps (httpx, pydantic, pandas, pytest, psutil) all support 3.13, so 3.13 would work
   — but the plan pins 3.12 for cross-member reproducibility and each member keeps a
   separate lock file. **Recommendation: install Python 3.12 via winget** and build the
   `.venv` from it, to match the pin exactly. (Alternative: proceed on 3.13 and record a
   one-line deviation in `decisions.md`.)
2. **Mac IP.** The W4 firewall rule and the demo link need `MAC_IP`. Not blocking for
   W1–W3; get it from Member B before W4.

---

## Proposed install plan (W1) — **awaiting your approval; nothing run yet**

Only **Ollama** is actually missing (git, VS Code, winget already present). Optionally
Python 3.12 per decision #1.

| # | Action | Exact command | Source | Disk |
|---|--------|---------------|--------|------|
| 1 | (optional) Python 3.12 | `winget install --id Python.Python.3.12 -e --source winget` | winget / python.org | ~100 MB |
| 2 | Ollama | `winget install --id Ollama.Ollama -e --source winget` | winget / ollama.com | ~1 GB app |
| 3 | Set env var | `setx OLLAMA_MAX_LOADED_MODELS 1` (user scope) | — | — |
| 4 | Create venv | `py -3.12 -m venv .venv` (or `python` if staying on 3.13) | — | small |
| 5 | Install deps | `.venv\Scripts\python -m pip install -r requirements-windows.txt` | PyPI | ~80 MB |
| 6 | Freeze lock | `.venv\Scripts\python -m pip freeze > requirements-windows.lock` | — | — |
| 7 | Verify | write + run `scripts/verify_tools.py` (checks git, python, ollama, `GET /api/version`) | — | — |

**Not in W1 (later phases, separate approval):**
- W2: `ollama pull` two models (sizes/licenses reviewed first).
- W4: `OLLAMA_HOST=0.0.0.0:11434`, switch Wi-Fi profile Public→Private, add the single
  inbound firewall rule scoped to `MAC_IP`.

**Will NOT install on this machine:** Docker, PostgreSQL, any model on behalf of Member B.

---

---

## W4 — LAN exposure runbook

> Superseded for use outside home: Tailscale access, see [remote-access.md](remote-access.md)
> (`scripts/setup_tailscale_access.ps1`, ADR-010). The LAN rule below still works at home.

**Needs before running:** the Mac's LAN IPv4 (`MAC_IP`) from Member B, plus your approval.
This machine's current Wi-Fi profile is **Public** and must be **Private** for the rule.

Automated by [scripts/setup_lan_access.ps1](../scripts/setup_lan_access.ps1). It:
1. Checks the Wi-Fi profile is Private (switches it only with `-SetPrivate`).
2. Sets user env var `OLLAMA_HOST=0.0.0.0:11434` and restarts Ollama.
3. Adds **one** inbound rule — TCP 11434 from `MAC_IP` only, **Private** profile only.

```powershell
# Preview (no changes):
.\scripts\setup_lan_access.ps1 -MacIp <MAC_IP>
# Apply after approval (also flips Public->Private):
.\scripts\setup_lan_access.ps1 -MacIp <MAC_IP> -SetPrivate -Apply
```

**Security:** the Ollama API is unauthenticated — expose it only to the Mac on a trusted
Private network. Never port-forward on the router; never use on public Wi-Fi. No rule is
added for Public/Domain profiles. Remove with
`Remove-NetFirewallRule -DisplayName "Ollama-Mac-only"`.

Member B then runs `make verify-link` on the Mac to confirm `api/tags` lists both models.

---

## How to restart / undo (reference)
- Ollama runs as a background service after install; `ollama list` confirms it.
- Remove an env var: `[Environment]::SetEnvironmentVariable('OLLAMA_MAX_LOADED_MODELS',$null,'User')`.
- The W4 firewall rule (when added) is removable with
  `Remove-NetFirewallRule -DisplayName "Ollama-Mac-only"`.
