# Run log (T9-B AI SQL Guard)

Append one entry per session (template from plan Appendix B):
`date time | DEVICE | Phase | Member`, then Goal / Commands / Versions / Result /
Evidence / Problems / Fix / Commit.

---

## 2026-11-15 | WINDOWS | Phase W0 | Member A
Goal:      Inspect the Windows machine; produce findings + an install plan. Change nothing.
Commands:  Get-CimInstance Win32_OperatingSystem/Processor/VideoController ; Get-PSDrive C ;
           Get-Command git/python/code/ollama/winget/docker ; Get-NetConnectionProfile ;
           Get-NetIPAddress ; Get-NetFirewallProfile ; Get-NetTCPConnection -LocalPort 11434
Versions:  git 2.49.0 · python 3.13.1 · VS Code 1.103.2 · winget v1.29.380 · Ollama NOT installed
Result:    PASS (inspection only). Hardware fits plan (i5-1135G7, 7.79 GB RAM, Iris Xe, 149 GB free).
           Missing: Ollama. Flags: Python 3.13 vs pinned 3.12; Wi-Fi profile is Public (W4 needs Private).
Evidence:  docs/setup-windows.md (section W0)
Problems:  none  | Fix: -
Commit:    (pending)
