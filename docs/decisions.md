# Architecture Decision Records (ADRs)

Shared decisions for T9-B. ADR-001..004 (schema, policy, RLS-via-current_user, arms)
are owned jointly / by Member B in Week 0. This file also records per-machine deviations.

---

## ADR-005 — Member A runs Python 3.13.1 on Windows (deviation from pinned 3.12)
**Date:** 2026-11-15 · **Machine:** Windows (Member A) · **Status:** Accepted

**Context.** The plan pins Python 3.12. The Windows machine already has Python 3.13.1
installed system-wide; no 3.12 is present.

**Decision.** Use the existing Python 3.13.1 for Member A's `.venv` rather than installing
3.12.

**Rationale.** All of Member A's dependencies (httpx, pydantic, pandas, psutil, pytest,
python-dotenv) fully support 3.13. The two members keep **separate** lock files
(`requirements-windows.lock` vs `requirements-mac.lock`) and only exchange data files, not
a shared Python runtime, so an exact interpreter match across machines is not required.

**Consequences.** `requirements-windows.lock` is frozen against 3.13. If any Member-A
dependency later proves incompatible with 3.13, fallback is `winget install
Python.Python.3.12` and rebuild the venv. To be declared in the paper's method as a minor
environment deviation.

---

## ADR-006 — Member B runs Python 3.13 on the Mac (aligned with ADR-005)
**Date:** 2026-11-15 · **Machine:** Mac (Member B) · **Status:** Accepted

**Context.** The plan pins Python 3.12. The Mac had only Homebrew Python 3.14.6.
Member A already runs 3.13 (ADR-005).

**Decision.** Install `python@3.13` from Homebrew and build Member B's `.venv` on it
(3.13.18), instead of 3.12.

**Rationale.** Keeps both machines on the same minor version, so shared code
(`src/`, `scripts/check_contracts.py`, tests) behaves identically. All Mac dependencies
support 3.13.

**Consequences.** `requirements-mac.lock` is frozen against 3.13. Declared in the paper's
method together with ADR-005.

---

## ADR-007 — Role and RLS implementation details (Member B, refines plan Section 5)
**Date:** 2026-11-15 · **Machine:** Mac (Member B) · **Status:** Proposed (review by Member A)

1. **Privileges granted directly to each login; no group roles, no memberships.** Makes
   `SET ROLE` impossible (not just useless) and keeps `NOINHERIT` meaningful.
2. **`lab_baseline` has BYPASSRLS.** Arm A means "no RLS"; with FORCE RLS on `orders`
   the baseline would otherwise see 0 rows. It still has SELECT only.
3. **Managers have SELECT on `manager_scope`, limited by RLS to their own row.** The
   orders policy subquery runs with the caller's privileges, so it needs this.
4. **Five manager logins** (`mgr_sales`, `mgr_it`, `mgr_hr`, `mgr_finance`, `mgr_ops`) —
   one per department, as the plan says; the question set uses four of them.
5. **Bootstrap superuser is `lab_super`** (`pg_` prefix is reserved by PostgreSQL). It is
   used only for container init and as ground truth in tests, never for generated SQL.
6. **Per-role defaults** read-only + `statement_timeout=3s` as an extra layer; the executor
   (M4) still sets READ ONLY + timeout per transaction.

**Member A review (2026-11-15): Accepted.** All six points are sound and consistent with
the arms and the question set:
- (1)/(5) Direct grants + `NOINHERIT` + a reserved-prefix-free `lab_super` used only for
  init/tests close the `SET ROLE` escalation path — matches ADR-003's "role not settable by
  the query" intent. Confirm the executor (M4) never logs in as `lab_super` or `owner_admin`.
- (2) `lab_baseline` BYPASSRLS is correct and *required* for arms A and C (both execute as
  `lab_baseline`, which the plan defines as "no RLS"); SELECT-only keeps it read-only. Please
  ensure BYPASSRLS lives **only** on `lab_baseline`, never on the per-user manager logins used
  in arms B/D.
- (3) Manager SELECT on `manager_scope` restricted by RLS to their own row is the right way to
  let the orders policy subquery run under caller privileges without widening scope.
- (4) Five manager logins, four used by the question set (`mgr_sales`, `mgr_it`, `mgr_finance`,
  `mgr_ops`); `mgr_hr` defined but unused — fine. Cross-dept questions Q039/Q040 correctly
  surfaced as `allowed_filtered` (RLS) in your M3 cross-check, exactly as designed.
No changes requested.

---

## ADR-008 — Prompt version p2: strip schema DRAFT comment before the 360 run (Member A)
**Date:** 2026-11-15 · **Machine:** Windows (Member A) · **Status:** Accepted

**Context.** `src/prompt.py` sends the entire `db/schema_for_prompt.md` to the model. In p1
the file began with an HTML DRAFT banner ("RECONCILE ON MERGE …"), so that comment leaked
into every prompt. Member B confirmed the schema **content** matches the live DB and is
approved unchanged (SHA-256 `ddf5fc30…7d41`).

**Decision.** Remove the DRAFT comment from `db/schema_for_prompt.md` and bump
`PROMPT_VERSION` to `p2`. Generate the final 360-query corpus under p2.

**Consequences.** New schema SHA-256 `fafbf5725c647f898f0d19baf92ca67c2fb8f1568902053b3d6fe0eb3ee7ef91`
(raw LF git-blob bytes, verified by Member B; content otherwise identical). A
regression test (`tests/test_prompt.py::test_schema_file_has_no_leaked_comment_or_draft_marker`)
now fails if any HTML comment/DRAFT marker reappears in the prompt. W3 benchmark timings
(taken under p1) remain representative. Corpus rows record `prompt_version` so results stay
attributable.

---

## ADR-009 — Validator v1.1: AND/OR defect found by the frozen corpus (Member B)
**Date:** 2026-11-15 · **Machine:** Mac (Member B) · **Status:** Accepted (team decision)

**Context.** Replaying corpus-v1 showed 3 queries (G0082–G0084, Q028, mgr_sales) blocked
with `function_not_allowed:and`. Cause: SQLGlot 30.31 models the boolean connectives
AND/OR as subclasses of `Func`, so the function allowlist rejected them. None of the 75
validator unit tests contained AND/OR. Plan Section 12 says not to tune the validator on
the test corpus after freezing.

**Decision.** Treat this as an implementation **defect**, not policy tuning: fix only this
(skip `exp.Connector` nodes in the function check), add regression tests (AND, OR, NOT,
BETWEEN … AND, and that an operator cannot launder a forbidden function/table), version
the validator `v1.1`, and re-run. No allowlist, table, column or function rule changed.

**Evidence kept.** v1 results stay committed under `results/raw/arm_results_validator-v1.csv`,
`results/tables/validator-v1/`, `results/figures/validator-v1/`. v1.1 results are the
primary set (`results/raw/arm_results.csv`, `results/tables/`, `results/figures/`).

**Consequences.** The paper reports both: the v1.1 numbers as the main result, and the
defect as an RQ2 finding — parser-based validators are brittle to parser-library
modelling choices, and the frozen corpus exposed a gap the hand-written tests missed.

## ADR-010 — Demo access to the Windows Ollama over Tailscale (Member B)
**Date:** 2026-11-17 · **Machine:** Mac (Member B) · **Status:** Accepted (author)

**Context.** The demo reached Ollama over the home LAN only (`Ollama-Mac-only`, Mac LAN IP,
Private profile). On another network the Mac cannot reach the laptop. The author proposed
filtering by MAC address. That is not possible across a router (a MAC is only visible inside
one LAN), it is easy to spoof, and Windows Firewall cannot filter on it. Port-forwarding
would expose an unauthenticated API to the internet.

**Decision.** Use Tailscale (WireGuard) between the two devices. Ollama stays on
`0.0.0.0:11434`, but Windows Firewall admits TCP 11434 only from the Mac's Tailscale IP and
only on the Tailscale adapter (`scripts/setup_tailscale_access.ps1`, dry-run by default). A
Tailscale access rule allows only the Mac to reach `winlm:11434`. Endpoints live in
`config/endpoints.env` (git-ignored); the dashboard's Automatic connection tries Tailscale
first, then the LAN. Layered diagnostics (`src/diagnostics.py`) explain every failure.

**Consequences.** The demo works from any network while the laptop is on, awake and
online (stay-awake on AC). The access rule changes from "Mac LAN IP" to "Mac device
identity + Mac Tailscale IP"; CLAUDE.md is updated accordingly. No effect on the frozen
corpus, models, prompts or results. Generation for any future corpus stays local on
Windows (plan Section 3.1).
