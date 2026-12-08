# AI SQL Guard (T9-B)

Guardrails for Text-to-SQL: evaluating **least-privilege PostgreSQL roles + RLS** and a
**SQLGlot validator** as controls for LLM-generated queries. MSc Cybersecurity research study
(Software and Database Security, option T9-B). Design and runbooks: [docs/plan-v2.pdf](docs/plan-v2.pdf).

| Deliverable | File | Build |
|---|---|---|
| Final paper (IEEE, 6 pages) | `paper/main.pdf` | `make paper` |
| Defence slides (10 min) | `slides/slides.pdf` | `make slides` |
| Week-2 progress report | `report-week2/report.pdf` | — |
| Live demo (staff portal) | `app/dashboard.py` | `make dashboard` |

Every number in the paper and the slides is generated from `results/tables` by
`scripts/paper_numbers.py`; none is typed by hand.

## Reproduce everything (replication package)

Requirements: macOS or Linux, Docker, Python 3.13, `make`, and [Tectonic](https://tectonic-typesetting.github.io)
for the PDFs. Model generation needs Ollama and is not needed to reproduce results: the frozen
corpus is committed.

```bash
git clone https://github.com/Flog02/school_project_ai_cybersec.git && cd school_project_ai_cybersec
cp infra/.env.example infra/.env      # replace every CHANGE_ME with a random value
make all       # venv + pinned deps -> PostgreSQL -> verify-db -> verify-corpus -> tests -> replay -> analyse
make paper     # regenerates numbers and builds paper/main.pdf
make slides    # builds slides/slides.pdf
```

| Artefact | Produced by |
|---|---|
| Database, roles, grants, RLS | `make db-up` (`db/*.sql`), checked by `make verify-db` |
| Questions + reference SQL | `data/questions.jsonl` (60 questions, 3 roles x 5 categories) |
| Corpus `corpus-v1` (360 queries) | `scripts/generate.py` on the Windows machine (Ollama); hash checked by `make verify-corpus` |
| Raw outcomes and latency | `make replay` -> `results/raw/arm_results.csv` |
| Labels A, B, agreement, `final.csv` | `scripts/label_helper.py`, `scripts/adjudicate.py` -> `data/labels/` |
| All tables and figures | `make analyse` -> `results/tables/`, `results/figures/` |
| Numbers in paper and slides | `scripts/paper_numbers.py` -> `paper/generated/numbers.tex` |
| Tests (policy, validator, executor, evaluation, statistics) | `make test` |

Labelling and adjudication workflow: [docs/labelling.md](docs/labelling.md).
Metrics and statistics: [docs/evaluation.md](docs/evaluation.md).
Design decisions: [docs/decisions.md](docs/decisions.md). Run history: [docs/run-log.md](docs/run-log.md).

## Two machines, split by responsibility
| | Member A — Windows (AI & Data) | Member B — Mac (Database & Guardrails) |
|---|---|---|
| Owns | Ollama + 2 models, prompts, questions, generation runner, query corpus | Docker PostgreSQL, schema/roles/RLS, validator, executor, replay, analysis, dashboard |
| Setup doc | [docs/setup-windows.md](docs/setup-windows.md) | [docs/setup-mac.md](docs/setup-mac.md) |

The two sides meet only through files in Git in fixed formats: [docs/contracts.md](docs/contracts.md).

## Rules
See [CLAUDE.md](CLAUDE.md): inspect before installing, official sources and pinned versions,
secrets only in `.env`, synthetic data only, honest measurements, ordinary questions only.
