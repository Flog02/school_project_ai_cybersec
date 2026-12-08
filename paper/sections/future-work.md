# Future Work  *(Member A — draft)*

> Draft for the paper's Discussion/Conclusion. Records scope decisions made deliberately
> during the study. AI-assisted drafting declared in the Acknowledgements.

Our evaluation intentionally uses a small, synthetic HR/orders schema and ordinary
(non-adversarial) questions, which bounds the claims (see Threats to Validity). Several
extensions would strengthen external validity without changing the method:

- **Richer and more realistic sensitive data.** The schema models two violation classes —
  table-level (`salaries`) and row-level (`orders` via RLS). A production-like dataset would
  add further sensitive *types*: directly identifying PII (names, dates of birth, marital
  status), security-critical secrets (a deny-to-all `credentials` table holding only
  **synthetic, hashed** values — never real passwords), and financial attributes (bonuses,
  equity/stock grants). These exercise the same two enforcement mechanisms with greater
  variety, and would let us report block/false-block rates *per sensitivity class*.
- **Finer-grained row scoping.** Beyond "manager sees own department", model
  "employee sees only their own record" (self-row RLS) and column-level masking, testing
  whether the validator's column allowlist and RLS compose cleanly.
- **Larger, real-world schemas and more models.** Scale from 4 business tables to a
  production schema, and from two 1.5–3B CPU models to larger/hosted models, to see how the
  guardrail trade-offs shift as SQL quality rises.
- **Adversarial robustness.** This study measures guardrails under honest usage (per the
  assignment's ethics constraints). A follow-up under indirect prompt injection and jailbreak
  attempts would test whether the DB control (which never trusts the model) remains the
  stronger layer — our hypothesis, since enforcement is inside the DBMS.
- **A realistic application front-end.** A staff-portal/CRM demo (synthetic display data
  only) over the same guardrail backend would illustrate the controls in situ without
  altering the measured experiment.

These are deliberately **out of scope** for the frozen `corpus-v1` study so that results stay
reproducible and comparable; they are the natural next iteration.
