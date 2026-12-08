<#
.SYNOPSIS
  Expose Ollama to the Mac ONLY, over Tailscale (works from any network). Run on Windows.

.DESCRIPTION
  Replaces "same Wi-Fi only" (setup_lan_access.ps1) with a device-identity-based path:
  the Mac and this laptop join the same private Tailscale network (WireGuard), and Windows
  Firewall admits TCP 11434 only from the Mac's Tailscale IP, only on the Tailscale adapter.
  Nothing is opened on the router; Ollama is never reachable from the internet.

  Changes (dry-run unless -Apply):
    1. Checks Tailscale is installed, running and signed in; prints this laptop's 100.x IP.
    2. Checks OLLAMA_HOST is 0.0.0.0:11434 (sets it and restarts Ollama only if needed).
    3. Adds ONE inbound rule 'Ollama-Tailscale-Mac-only':
         TCP 11434, RemoteAddress = Mac Tailscale IP, InterfaceAlias = Tailscale, Allow.
    4. Lists other inbound rules that allow Ollama (e.g. Windows' automatic 'ollama.exe'
       rules) and removes them only with -RemoveOtherOllamaRules.
    5. With -RemoveLanRule: removes the old 'Ollama-Mac-only' LAN rule.
    6. With -StayAwakeOnAC: never sleep / hibernate on AC power, lid close = do nothing on AC
       (a sleeping laptop cannot be reached or woken over the internet).

  SECURITY: the Ollama API has no authentication. Never port-forward 11434 on a router.
  Also restrict the tailnet itself (Tailscale access controls; docs/remote-access.md).

.PARAMETER MacTailscaleIp
  The Mac's Tailscale IPv4 (100.x.y.z). On the Mac: `tailscale ip -4` or the Tailscale menu.

.EXAMPLE
  # Preview (no changes):
  .\scripts\setup_tailscale_access.ps1 -MacTailscaleIp 100.101.102.103
  # Apply from an elevated PowerShell:
  .\scripts\setup_tailscale_access.ps1 -MacTailscaleIp 100.101.102.103 -StayAwakeOnAC -Apply

.NOTES
  Undo: see docs/remote-access.md, "Undo".
#>
param(
    [Parameter(Mandatory = $true)][string]$MacTailscaleIp,
    [switch]$RemoveLanRule,
    [switch]$RemoveOtherOllamaRules,
    [switch]$StayAwakeOnAC,
    [switch]$Apply
)

$ErrorActionPreference = 'Stop'
$RuleName = 'Ollama-Tailscale-Mac-only'
$LanRule = 'Ollama-Mac-only'
$dry = -not $Apply
function Act($desc, $block) {
    if ($dry) { Write-Host "[DRY-RUN] $desc" -ForegroundColor Yellow }
    else { Write-Host "[APPLY]   $desc" -ForegroundColor Green; & $block }
}
function Stop-With($msg) { Write-Host "STOP: $msg" -ForegroundColor Red; exit 1 }

Write-Host "=== Ollama over Tailscale (Mac = $MacTailscaleIp) ===" -ForegroundColor Cyan
if ($dry) { Write-Host "DRY-RUN mode: no changes will be made. Add -Apply to execute." -ForegroundColor Yellow }

# 0) Input + elevation
$ip = $null
if (-not [System.Net.IPAddress]::TryParse($MacTailscaleIp, [ref]$ip)) { Stop-With "'$MacTailscaleIp' is not an IPv4 address." }
$b = $ip.GetAddressBytes()
if (-not ($b[0] -eq 100 -and $b[1] -ge 64 -and $b[1] -le 127)) {
    Stop-With "$MacTailscaleIp is not a Tailscale address (100.64.0.0/10). Use the Mac's Tailscale IP, not its Wi-Fi IP."
}
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if ($Apply -and -not $admin) { Stop-With "Run from an elevated PowerShell (Run as administrator) to apply." }

# 1) Tailscale present, running, signed in
$ts = (Get-Command tailscale -ErrorAction SilentlyContinue).Source
if (-not $ts -and (Test-Path 'C:\Program Files\Tailscale\tailscale.exe')) { $ts = 'C:\Program Files\Tailscale\tailscale.exe' }
if (-not $ts) { Stop-With "Tailscale is not installed. Install it from https://tailscale.com/download/windows and sign in." }
$status = & $ts status --json 2>$null | ConvertFrom-Json
if (-not $status -or $status.BackendState -ne 'Running') {
    Stop-With "Tailscale is not connected (state: $($status.BackendState)). Open Tailscale and sign in / connect."
}
$myIp = (& $ts ip -4).Trim()
Write-Host "Tailscale: Running. This laptop = $($status.Self.HostName) / $myIp"
$peer = $status.Peer.PSObject.Properties.Value | Where-Object { $_.TailscaleIPs -contains $MacTailscaleIp }
if ($peer) { Write-Host "Mac found in tailnet: $($peer.HostName) (online: $($peer.Online))" }
else { Write-Host "WARNING: $MacTailscaleIp is not (yet) a device in this tailnet." -ForegroundColor Yellow }
if (-not (Get-NetAdapter -Name 'Tailscale' -ErrorAction SilentlyContinue)) {
    Stop-With "Network adapter 'Tailscale' not found (Get-NetAdapter). Is Tailscale fully installed?"
}

# 2) OLLAMA_HOST must listen beyond localhost (the firewall does the restricting)
$current = [Environment]::GetEnvironmentVariable('OLLAMA_HOST', 'User')
Write-Host "OLLAMA_HOST (User) = '$current'"
if ($current -ne '0.0.0.0:11434') {
    Act "setx OLLAMA_HOST=0.0.0.0:11434 (User) and restart Ollama" {
        [Environment]::SetEnvironmentVariable('OLLAMA_HOST', '0.0.0.0:11434', 'User')
        Get-Process ollama* -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 2
        $exe = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama app.exe'
        if (Test-Path $exe) { Start-Process $exe } else { Write-Host "Start Ollama manually." }
    }
}

# 3) The single allow rule
Act "Add inbound rule '$RuleName' (TCP 11434 from $MacTailscaleIp, adapter Tailscale)" {
    if (Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue) {
        Remove-NetFirewallRule -DisplayName $RuleName
    }
    New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Protocol TCP -LocalPort 11434 `
        -RemoteAddress $MacTailscaleIp -InterfaceAlias 'Tailscale' -Profile Any -Action Allow | Out-Null
}

# 4) Other rules that would let anyone else in
$others = Get-NetFirewallRule -Direction Inbound -Action Allow -Enabled True -ErrorAction SilentlyContinue |
    Where-Object { $_.DisplayName -match 'ollama' -and $_.DisplayName -notin @($RuleName, $LanRule) }
if ($others) {
    Write-Host "Other inbound ALLOW rules mentioning Ollama:" -ForegroundColor Yellow
    $others | ForEach-Object { Write-Host "  - $($_.DisplayName) [$($_.Profile)]" }
    if ($RemoveOtherOllamaRules) {
        foreach ($r in $others) { Act "Remove rule '$($r.DisplayName)'" { Remove-NetFirewallRule -Name $r.Name } }
    } else { Write-Host "  (keep or remove with -RemoveOtherOllamaRules; they may widen access)" }
}

# 5) Old LAN rule
if ($RemoveLanRule -and (Get-NetFirewallRule -DisplayName $LanRule -ErrorAction SilentlyContinue)) {
    Act "Remove old LAN rule '$LanRule'" { Remove-NetFirewallRule -DisplayName $LanRule }
}

# 6) Stay awake on AC power
if ($StayAwakeOnAC) {
    Act "Power (AC): never sleep, never hibernate, lid close = do nothing" {
        powercfg /change standby-timeout-ac 0
        powercfg /change hibernate-timeout-ac 0
        powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
        powercfg /setactive SCHEME_CURRENT
    }
}

if (-not $dry) {
    Write-Host "`nResult:" -ForegroundColor Cyan
    Get-NetFirewallRule -DisplayName $RuleName | Get-NetFirewallAddressFilter |
        Select-Object RemoteAddress | Format-Table -AutoSize
    Get-NetTCPConnection -LocalPort 11434 -State Listen -ErrorAction SilentlyContinue |
        Select-Object LocalAddress, LocalPort | Format-Table -AutoSize
    Write-Host "On the Mac:  make diagnose   (or set WIN_OLLAMA_TS_URL=http://${myIp}:11434)"
}
