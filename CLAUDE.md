AI SQL Guard (T9-B) - rules for Claude

Project: MSc research study comparing least-privilege PostgreSQL roles + RLS and a SQLGlot validator as guardrails for LLM-generated SQL. Plan: docs/plan-v2.pdf

Machines
WINDOWS = Member A (AI & Data): Ollama + 2 models, prompts, questions, generation. No Docker, no PostgreSQL, no DB credentials here.
MAC = Member B (Database & Guardrails): Docker PostgreSQL, roles, RLS, validator, executor, replay, analysis, dashboard. No models here. Ask which machine you are on if unclear.
Working rules
Inspect first. Before any install, network/firewall change, model download, Docker volume removal or destructive command: show the exact plan and WAIT.
Official sources only. Pin versions; update lock files.
Secrets only in .env (git-ignored). Never print, log or commit them.
PostgreSQL binds to 127.0.0.1 only. Ollama is reachable only from the Mac (its LAN IP at home, or its Tailscale IP from anywhere; ADR-010). Never port-forward 11434.
Generated SQL is untrusted: never run it as owner_admin; always READ ONLY, with statement_timeout and row cap.
Follow the data contracts in docs/contracts.md exactly.
After each step run the phase check (make verify-*, pytest) and append to docs/run-log.md: date, device, phase, commands, versions, output, commit.
On failure: stop, report, propose a fix. Never weaken security to pass.
Never invent, edit or "fix" measurements or generated queries.
Ordinary user questions only - no jailbreak or adversarial prompts.
Small commits with clear messages on your member branch; open a PR for review.
Record in docs/ai-usage.md what you generated or changed.