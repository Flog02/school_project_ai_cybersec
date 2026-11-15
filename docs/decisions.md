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
