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
