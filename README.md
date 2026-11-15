# AI SQL Guard (T9-B)

Guardrails for Text-to-SQL: evaluating **least-privilege PostgreSQL roles + RLS** and a
**SQLGlot validator** as controls for LLM-generated queries. MSc Cybersecurity research
study. Full design and runbooks: [docs/plan-v2.pdf](docs/plan-v2.pdf).

## Two machines, split by responsibility
| | Member A — Windows (AI & Data) | Member B — Mac (Database & Guardrails) |
|---|---|---|
| Owns | Ollama + 2 models, prompts, questions, generation runner, query corpus | Docker PostgreSQL, schema/roles/RLS, validator, executor, replay, analysis, dashboard |
| Setup doc | [docs/setup-windows.md](docs/setup-windows.md) | docs/setup-mac.md |

The two sides meet **only** through files in Git in fixed formats — see
[docs/contracts.md](docs/contracts.md).

## Status
Week 0 / Phase W0 complete on Windows (inspection + scaffolding). Nothing installed or
measured yet; every number in the plan is a target, not a result. See
[docs/run-log.md](docs/run-log.md).

## Reproduce (target; populated as phases land)
```
make all   # setup → db-up → generate → replay → analyse → figures
```

## Rules
See [CLAUDE.md](CLAUDE.md): inspect before installing, official sources + pinned
versions, secrets only in `.env`, synthetic data only, honest measurements.
