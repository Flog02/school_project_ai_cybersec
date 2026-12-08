<#
.SYNOPSIS
  Phase W4 - expose Ollama to the Mac ONLY, over the LAN. Run on the Windows machine.

.DESCRIPTION
  Makes three changes (plan Section 8, Phase W4):
    1. Verifies the Wi-Fi network profile is Private (will NOT change it without -SetPrivate).
    2. Sets user env var OLLAMA_HOST=0.0.0.0:11434 and restarts Ollama.
    3. Adds ONE inbound firewall rule allowing TCP 11434 from the Mac's IP, Private profile only.

  SECURITY: The Ollama API has no authentication. It must only ever be reachable from the
  Mac on a trusted Private network. Never port-forward on the router; never use on public Wi-Fi.

.PARAMETER MacIp
  The MacBook's LAN IPv4 address (get it from Member B). Required.

.PARAMETER SetPrivate
  If the Wi-Fi profile is Public, switch it to Private. Omit to only check and stop.

.PARAMETER Apply
  Actually make the changes. Without -Apply the script runs in dry-run mode and only prints
  what it would do.

.EXAMPLE
  # Preview only:
  .\scripts\setup_lan_access.ps1 -MacIp 192.168.100.5
  # Apply (after approval), switching the profile to Private if needed:
  .\scripts\setup_lan_access.ps1 -MacIp 192.168.100.5 -SetPrivate -Apply
#>
param(
    [Parameter(Mandatory = $true)][string]$MacIp,
    [switch]$SetPrivate,
    [switch]$Apply
)

$ErrorActionPreference = 'Stop'
$RuleName = 'Ollama-Mac-only'
$dry = -not $Apply
function Act($desc, $block) {
    if ($dry) { Write-Host "[DRY-RUN] $desc" -ForegroundColor Yellow }
    else { Write-Host "[APPLY]   $desc" -ForegroundColor Green; & $block }
}

Write-Host "=== Phase W4: LAN access for Ollama (Mac = $MacIp) ===" -ForegroundColor Cyan
if ($dry) { Write-Host "DRY-RUN mode: no changes will be made. Add -Apply to execute." -ForegroundColor Yellow }

# 1) Network profile must be Private
$prof = Get-NetConnectionProfile | Where-Object { $_.IPv4Connectivity -ne 'Disconnected' } | Select-Object -First 1
Write-Host ("Current profile: {0} = {1}" -f $prof.InterfaceAlias, $prof.NetworkCategory)
if ($prof.NetworkCategory -ne 'Private') {
    if ($SetPrivate) {
        Act "Set '$($prof.InterfaceAlias)' network category to Private" {
            Set-NetConnectionProfile -InterfaceIndex $prof.InterfaceIndex -NetworkCategory Private
        }
    } else {
        Write-Host "STOP: profile is $($prof.NetworkCategory). Re-run with -SetPrivate (and -Apply) to switch it." -ForegroundColor Red
        if (-not $Apply) { } else { return }
    }
}

# 2) OLLAMA_HOST + restart Ollama
Act "setx OLLAMA_HOST=0.0.0.0:11434 (User) and restart Ollama" {
    [Environment]::SetEnvironmentVariable('OLLAMA_HOST', '0.0.0.0:11434', 'User')
    Get-Process ollama* -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
    $exe = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama app.exe'
    if (Test-Path $exe) { Start-Process $exe } else { Write-Host "Start Ollama manually." }
}

# 3) Single inbound firewall rule, Mac IP only, Private profile only
Act "Add inbound firewall rule '$RuleName' (TCP 11434 from $MacIp, Private)" {
    if (Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue) {
        Remove-NetFirewallRule -DisplayName $RuleName
    }
    New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Protocol TCP `
        -LocalPort 11434 -RemoteAddress $MacIp -Profile Private -Action Allow | Out-Null
}

if (-not $dry) {
    Write-Host "`nResulting rule:" -ForegroundColor Cyan
    Get-NetFirewallRule -DisplayName $RuleName |
        Get-NetFirewallAddressFilter | Format-List RemoteAddress
    Write-Host "Verify from the Mac:  curl http://<WIN_IP>:11434/api/tags"
    Write-Host "Remove later with:    Remove-NetFirewallRule -DisplayName '$RuleName'"
}
