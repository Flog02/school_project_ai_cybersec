# Remote access to the Windows LLM (Tailscale) — demo only

**Goal:** use the Windows laptop's Ollama from the Mac on any network (home, university,
phone hotspot), while **only the Mac** can reach it. Decision record: ADR-010.

**Scope:** the study's queries are already generated and frozen (`corpus-v1`); this changes
only how the live dashboard reaches Ollama. It does not change any model, prompt or result.

## Why not MAC-address filtering or port forwarding
- A MAC address is only visible inside one local network; behind a router the Windows
  laptop sees the router's MAC. It is also trivial to spoof, and Windows Firewall cannot
  filter on it.
- Port-forwarding 11434 would put an **unauthenticated** API on the internet. Never do it.
- **Tailscale** (WireGuard) gives each device a cryptographic identity and a stable private
  `100.x.y.z` address. Connections are end-to-end encrypted and need no router changes.

## Layers of protection
| Layer | Control |
|---|---|
| Tailnet membership | only devices signed in to your Tailscale account |
| Tailscale access rule | only the Mac may open `tcp:11434` on the Windows laptop |
| Windows Firewall | `Ollama-Tailscale-Mac-only`: TCP 11434, Mac's 100.x IP only, Tailscale adapter only |
| Old LAN path | `Ollama-Mac-only` (Mac LAN IP, Private profile); remove it if you no longer need it |

## Setup

### 1. Mac (can be done now)
1. Install Tailscale: `brew install --cask tailscale` (or the Mac App Store), open it, and
   sign in.
2. Note the Mac's Tailscale IP from the menu-bar icon (or run `tailscale ip -4`).

### 2. Windows (next time you have the laptop)
1. Install Tailscale from <https://tailscale.com/download/windows> and sign in **with the
   same account**.
2. Tailscale settings: enable **Run unattended**, so it connects before anyone logs in.
3. In the admin console (<https://login.tailscale.com/admin/machines>), open the Windows
   machine and choose **Disable key expiry**, so the server does not drop out after 180 days.
4. `git pull` on the `member-b` branch (or merge it), then in an **elevated** PowerShell:
   ```powershell
   # Preview first (no changes):
   .\scripts\setup_tailscale_access.ps1 -MacTailscaleIp 100.x.y.z
   # Apply: firewall rule + stay awake on AC power
   .\scripts\setup_tailscale_access.ps1 -MacTailscaleIp 100.x.y.z -StayAwakeOnAC -Apply
   # Optional: -RemoveLanRule (old Wi-Fi rule), -RemoveOtherOllamaRules (auto-created rules)
   ```

### 3. Tailscale access rule (admin console → Access controls)
By default every device in a tailnet can reach every other device. Restrict this one port
to the Mac. Replace the names and IPs with yours, and keep any rules you already rely on
(for example Remote Desktop), because this policy replaces the default allow-all:
```json
{
  "hosts": {
    "mac":   "100.a.b.c",
    "winlm": "100.d.e.f"
  },
  "acls": [
    { "action": "accept", "src": ["mac"], "dst": ["winlm:11434"] }
  ]
}
```

### 4. Keep the server reachable
- The laptop must stay **on, awake and online**. `-StayAwakeOnAC` sets "never sleep",
  "never hibernate" and "lid close = do nothing" for AC power only (battery unchanged).
- Wake-on-LAN does not work across the internet. If the laptop sleeps, someone has to wake it.
- After a reboot, Ollama starts only when a user logs in, while Tailscale (unattended)
  starts at boot. Log in once after each reboot.

### 5. Mac configuration
```bash
cp config/endpoints.env.example config/endpoints.env   # git-ignored
# edit: WIN_OLLAMA_TS_URL=http://<windows-tailscale-name>:11434   (or the 100.x IP)
make diagnose        # layer-by-layer check of the database and every endpoint
make verify-link     # pinned models + one generation
make dashboard       # Connection: Automatic tries Tailscale first, then the home LAN
```

## Troubleshooting (what `make diagnose` / System status reports)
| Finding | Meaning | What to do |
|---|---|---|
| This Mac's network: Failed | the Mac has no network | connect to Wi-Fi or a hotspot |
| Tailscale: not installed / not running / needs login | VPN down on the Mac | open Tailscale, sign in, connect |
| Tailscale: Windows offline (last seen …) | laptop off, asleep, no internet, or Tailscale stopped | wake it; check its internet and Tailscale |
| Local network: Failed | LAN URL used from another network | use the Tailscale endpoint |
| Windows host: refused | laptop is up, Ollama is not listening | start Ollama; `OLLAMA_HOST=0.0.0.0:11434` |
| Windows host: timeout while the Windows laptop is online | firewall drops the Mac | re-run the script with the Mac's current 100.x IP |
| Ollama service: Failed | port 11434 answers, but not as Ollama | restart Ollama; check the port |
| Model: Failed / Check | model missing or digest changed | compare `ollama list` with docs/models.md; do not re-pull |
| Generation: timeout | model loading or CPU busy | ask again; close apps on Windows |
| Generation: memory | not enough RAM | close apps; use `qwen2.5-coder:1.5b` |

## Undo
**Windows** (elevated):
```powershell
Remove-NetFirewallRule -DisplayName 'Ollama-Tailscale-Mac-only'
powercfg /change standby-timeout-ac 30 ; powercfg /change hibernate-timeout-ac 60
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 1 ; powercfg /setactive SCHEME_CURRENT
```
Then uninstall Tailscale (or just disconnect it).

**Mac:** quit Tailscale, or run `brew uninstall --cask tailscale`; delete `config/endpoints.env`.
