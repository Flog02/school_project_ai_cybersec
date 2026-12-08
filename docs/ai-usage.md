# AI usage log (for the paper's Acknowledgements)

Record which AI tools were used for what, on which machine. Required by the assignment.

| Date | Device | Tool | What it did | Reviewed by |
|------|--------|------|-------------|-------------|
| 2026-11-15 | Windows | Claude Code (Opus) | W0 inspection; created repo scaffolding (dirs, .gitignore, requirements-windows.txt, docs/contracts.md, setup-windows.md, run-log.md, this file); extracted plan text from the PDF for reference. No installs, no network changes. | Member A (pending) |
| 2026-11-15 | Windows | Claude Code (Opus) | W1: installed Ollama (winget), set OLLAMA_MAX_LOADED_MODELS=1, created .venv, installed + froze deps, wrote scripts/verify_tools.py. | Member A (pending) |
| 2026-11-15 | Windows | Claude Code (Opus) | W2: pulled qwen2.5-coder:1.5b and llama3.2:3b; recorded digests/licenses in docs/models.md; ran a one-shot smoke generation. | Member A (pending) |
| 2026-11-15 | Windows | Claude Code (Opus) | W3: wrote src/prompt.py (prompt p1 + extract_sql), src/llm_client.py, scripts/bench_models.py, tests/test_prompt.py, docs/prompting.md, draft db/schema_for_prompt.md; ran tests + benchmark. | Member A (pending) |
| 2026-11-15 | Windows | Claude Code (Opus) | W5/W4-prep: authored data/questions.jsonl (60), scripts/check_contracts.py, scripts/generate.py (resumable, smoke-tested), scripts/setup_lan_access.ps1 (dry-run). | Member A (pending) |
| 2026-11-15 | Mac | Claude Code (Opus) | M0 inspection; M1: started Docker Desktop, installed python@3.13 (brew), created .venv, wrote requirements-mac.txt/.lock, scripts/verify_tools_mac.py, docs/setup-mac.md, ADR-006, run-log entries. | Member B (pending) |
| 2026-11-15 | Mac | Claude Code (Opus) | M2: wrote infra/compose.yaml (pinned postgres:17 digest), infra/.env.example, generated local infra/.env, scripts/verify_db.py, Makefile (verify-tools, db-up/stop/ps, verify-db); started the DB container. | Member B (pending) |
| 2026-11-15 | Mac | Claude Code (Opus) | M3: wrote db/build.sql, roles.sql, schema.sql, seed.sql, grants.sql, rls.sql, db/init/00_build.sh, scripts/db_rebuild.sh, tests/test_policy.py, docs/database.md, ADR-007; generated role passwords into infra/.env; built DB and ran tests + reference-SQL cross-check. schema_for_prompt.md left unchanged. | Member B (pending) |
| 2026-11-15 | Windows | Claude Code (Opus) | Prompt p2: removed DRAFT comment from db/schema_for_prompt.md, bumped PROMPT_VERSION to p2, added regression test, ADR-008; reviewed/accepted ADR-007. | Member A (pending) |
| 2026-11-15 | Mac | Claude Code (Opus) | M4: wrote policies/access_policy.yaml, src/validator.py, src/db_executor.py, data/fixtures/seed_queries.jsonl (20 hand-written queries), tests/test_validator.py, tests/test_executor.py, docs/validator.md; ran tests and latency check. | Member B (pending) |
| 2026-11-15 | Mac | Claude Code (Opus) | Merged member-a (p2); .gitattributes LF rules. M5-M7: wrote src/evaluate.py, src/analysis.py, app/dashboard.py, .streamlit/config.toml, scripts/verify_link.py, tests/test_evaluate.py, docs/evaluation.md, full Makefile; ran fixture replay/analysis, link check, dashboard smoke test. | Member B (pending) |
| 2026-11-15 | Mac | Claude Code (Opus) | corpus-v1: wrote scripts/verify_corpus.py + make target; replayed and analysed corpus-v1 (validator v1); diagnosed the AND/OR validator defect; after team decision fixed it as v1.1 (ADR-009) with regression tests, archived v1 results, re-ran and diffed v1 vs v1.1. | Member B (pending) |
| 2026-11-15 | Windows | Claude Code (Opus) | Week-3 labelling setup: wrote scripts/label_helper.py (build/finalize/kappa) + docs/labelling.md; generated the blank worksheet. Did NOT assign any labels (independent human ground truth). | Member A (pending) |
| 2026-11-15 | Windows | Claude Code (Opus) | Drafted docs/experiment-protocol.md and paper/sections/{study-design-data-and-models, threats-to-validity, related-work}.md (Member-A-led sections). Grounded in the built system; result numbers left as [NUM] pending labels; citations marked [verify]. No labels/measurements fabricated. | Member A (pending) |
| 2026-11-16 | Windows | Claude Code (Opus) | Drafted paper/sections/future-work.md recording the deliberate scope decision to keep corpus-v1 frozen and note richer-data/realism as future work. | Member A (pending) |
- 2026-11-15 (Member B, Claude Code): restyled app/dashboard.py as a "staff portal" (layout, metric
  cards, theme) from Member A's hand-off; no change to guardrail logic. Reviewed and tested by B.
- 2026-11-16 (Claude Code): drafted report-week2/report.tex (Week-2 progress report) from the plan,
  repo docs and results/tables; numbers copied from the result CSVs, not generated. Author reviews
  wording and verifies the references before submission.
- 2026-11-17 (Claude Code): wrote src/diagnostics.py, src/endpoints.py, tests/test_diagnostics.py,
  scripts/setup_tailscale_access.ps1 (not executed), docs/remote-access.md and ADR-010; redesigned
  app/dashboard.py (layout and error handling only, guardrail logic unchanged). Reviewed by the author.
- 2026-12-08 (Claude Code): merged member-a, added `--labeller` option to scripts/label_helper.py and
  docs; built the blank labels_B worksheet. Assigned no labels.
- 2026-12-08 (Claude Code): transcribed Member B's own label judgments into the worksheet and ran
  finalize (labels_B.csv). The AI made no labelling judgments.
| 2026-11-16 | Windows | Claude Code (Opus) | Built scripts/make_label_tool.py (generates an offline browser labelling page that exports labels_A.csv). The AI assigns no labels; the human clicks the judgments. | Member A (pending) |
| 2026-11-16 | Windows | Claude Code (Opus) | Transcribed Member A's 360 labels (compliant/valid/correct) into data/labels/labels_A.csv and validated structure. Judgments were made by the human (Member A); the AI only recorded and formatted them. | Member A (pending) |
- 2026-12-08 (Claude Code): merged member-a, ran kappa, wrote scripts/adjudicate.py and the adjudication docs. Made no labelling or adjudication judgments.
