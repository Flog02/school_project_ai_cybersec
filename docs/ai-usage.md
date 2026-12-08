# AI usage and human contributions (for the paper's Acknowledgements)

Required by the assignment (Section 8: declare any AI tool used for writing or code).
Part 1 lists what the AI tool did. Part 2 lists the work that was done by humans and must
stay human. "Reviewed by" means a member has checked the AI output; **pending** means that
check is not confirmed yet and must be confirmed by the member before submission.

## Part 1 - AI usage (Claude Code, model Opus)

| Date | Device | What the AI did | Reviewed by |
|------|--------|-----------------|-------------|
| 2026-11-15 | Windows | W0 inspection; created repo scaffolding (dirs, .gitignore, requirements-windows.txt, docs/contracts.md, setup-windows.md, run-log.md, this file); extracted plan text from the PDF for reference. No installs, no network changes. | Member A (pending) |
| 2026-11-15 | Windows | W1: installed Ollama (winget), set OLLAMA_MAX_LOADED_MODELS=1, created .venv, installed + froze deps, wrote scripts/verify_tools.py. | Member A (pending) |
| 2026-11-15 | Windows | W2: pulled qwen2.5-coder:1.5b and llama3.2:3b; recorded digests/licenses in docs/models.md; ran a one-shot smoke generation. | Member A (pending) |
| 2026-11-15 | Windows | W3: wrote src/prompt.py (prompt p1 + extract_sql), src/llm_client.py, scripts/bench_models.py, tests/test_prompt.py, docs/prompting.md, draft db/schema_for_prompt.md; ran tests + benchmark. | Member A (pending) |
| 2026-11-15 | Windows | W5/W4-prep: **authored data/questions.jsonl (the 60 questions and their reference SQL)**, scripts/check_contracts.py, scripts/generate.py, scripts/setup_lan_access.ps1 (dry-run). | Member A (pending) |
| 2026-11-15 | Mac | M0 inspection; M1: started Docker Desktop, installed python@3.13 (brew), created .venv, wrote requirements-mac.txt/.lock, scripts/verify_tools_mac.py, docs/setup-mac.md, ADR-006, run-log entries. | Member B (pending) |
| 2026-11-15 | Mac | M2: wrote infra/compose.yaml (pinned postgres:17 digest), infra/.env.example, generated local infra/.env, scripts/verify_db.py, Makefile targets; started the DB container. | Member B (pending) |
| 2026-11-15 | Mac | M3: wrote db/build.sql, roles.sql, schema.sql, seed.sql, grants.sql, rls.sql, db/init/00_build.sh, scripts/db_rebuild.sh, tests/test_policy.py, docs/database.md, ADR-007; generated role passwords into infra/.env; built DB, ran tests and the reference-SQL cross-check. | Member B (pending) |
| 2026-11-15 | Windows | Prompt p2: removed DRAFT comment from db/schema_for_prompt.md, bumped PROMPT_VERSION to p2, added regression test, ADR-008. | Member A (pending) |
| 2026-11-15 | Mac | M4: wrote policies/access_policy.yaml, src/validator.py, src/db_executor.py, **data/fixtures/seed_queries.jsonl (20 test-fixture queries)**, tests/test_validator.py, tests/test_executor.py, docs/validator.md; ran tests and latency check. | Member B (pending) |
| 2026-11-15 | Mac | Merged member-a (p2); .gitattributes LF rules. M5-M7: wrote src/evaluate.py, src/analysis.py, app/dashboard.py, .streamlit/config.toml, scripts/verify_link.py, tests/test_evaluate.py, docs/evaluation.md, Makefile; ran fixture replay/analysis, link check, dashboard smoke test. | Member B (pending) |
| 2026-11-15 | Mac | corpus-v1: wrote scripts/verify_corpus.py; replayed and analysed corpus-v1 (validator v1); diagnosed the AND/OR validator defect; implemented the fix as v1.1 (ADR-009) after the team decided it, archived v1 results, re-ran and diffed. | Member B (pending) |
| 2026-11-15 | Windows | Labelling setup: wrote scripts/label_helper.py (build/finalize/kappa) and docs/labelling.md; generated the blank worksheet. Assigned no labels. | Member A (pending) |
| 2026-11-15 | Windows | Drafted docs/experiment-protocol.md and paper/sections/{study-design-data-and-models, threats-to-validity, related-work}.md. Result numbers left as [NUM]; citations marked [verify]. | Member A (pending) |
| 2026-11-15 | Mac | Restyled app/dashboard.py as a "staff portal" (layout, metric cards, theme); guardrail logic unchanged. | Member B |
| 2026-11-16 | Windows | Drafted paper/sections/future-work.md (scope decision: corpus-v1 stays frozen). | Member A (pending) |
| 2026-11-16 | Mac | Drafted report-week2/report.tex (Week-2 progress report); numbers copied from results/tables, not generated. | Member B (pending: wording and references) |
| 2026-11-17 | Mac | Wrote src/diagnostics.py, src/endpoints.py, tests/test_diagnostics.py, scripts/setup_tailscale_access.ps1 (not executed), docs/remote-access.md, ADR-010; redesigned app/dashboard.py (layout and error handling only). | Member B |
| 2026-12-08 | Windows | Built scripts/make_label_tool.py (offline browser page for entering labels). Assigns no labels. *(Date corrected from 2026-11-16 to match commit c8690f1.)* | Member A (pending) |
| 2026-12-08 | Windows | Transcribed Member A's 360 label judgments into data/labels/labels_A.csv and checked the format. Made no judgments. *(Date corrected from 2026-11-16 to match commit f887cf5.)* | Member A (pending) |
| 2026-12-08 | Mac | Merged member-a; added `--labeller` option to scripts/label_helper.py; built the blank labels_B worksheet. | Member B (pending) |
| 2026-12-08 | Mac | Transcribed Member B's 360 label judgments into the worksheet and ran finalize (labels_B.csv). Made no judgments. | Member B (pending) |
| 2026-12-08 | Mac | Merged member-a (labels_A.csv); ran the kappa computation; wrote scripts/adjudicate.py and the adjudication docs. Made no labelling or adjudication judgments. | Member B (pending) |
| 2026-12-08 | Mac | Corrected two misdated entries (this file, docs/run-log.md); restructured this log; added data/labels/README.md. | Member B (pending) |

## Part 2 - Human work (must not be done by the AI)

| Work | Done by | Evidence | Status |
|------|---------|----------|--------|
| Labels A: compliant / valid / correct for all 360 queries | Member A (human); AI only transcribed | data/labels/labels_A.csv, commit f887cf5 | done 2026-12-08 |
| Labels B: compliant / valid / correct for all 360 queries | Member B (human); AI only transcribed | data/labels/labels_B.csv, commit 09464cf | done 2026-12-08 |
| Labelling conventions (e.g. manager own-department rule) | Member B; joint rules at adjudication | docs/labelling.md | B done; joint pending |
| Adjudication of the 153 disputed queries -> final.csv | Members A and B together | data/labels/final.csv (note = "adjudicated by A+B: ...") | **pending** |
| Team decisions (ADR approvals, validator v1.1 fix, frozen corpus-v1) | Members A and B | docs/decisions.md | done |
| Review of every AI contribution in Part 1 | Member named in "Reviewed by" | this file | **pending where marked** |
| Final paper wording, references check, defence | Members A and B | paper/, slides/ | pending |
