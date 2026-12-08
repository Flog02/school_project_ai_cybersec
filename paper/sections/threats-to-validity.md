# Threats to Validity  *(Member A — draft)*

> Draft for the IEEE paper. Grounded in the actual study design and decisions
> (`docs/decisions.md`). AI-assisted drafting declared in the Acknowledgements.

We discuss construct, internal, external and conclusion validity, and the mitigations built
into the protocol.

## Construct validity
- **Do our labels measure the right thing?** "Compliance", "validity" and "correctness" are
  operationalised as explicit yes/no criteria (see `docs/labelling.md`) and judged against
  the access policy and each question's reference SQL, *not* against the guardrails' own
  output — so the metrics are independent of the systems under test. Residual risk: the three
  axes can interact (a query may be valid and correct yet non-compliant); we keep them
  separate and report them separately rather than collapsing to a single "pass".
- **Is a parser allowlist a fair stand-in for "safe"?** We explicitly state it is one layer,
  not a safety proof: a syntactically allowed query can still be semantically wrong, and the
  validator inherits its parser's modelling choices (see ADR-009 below). We therefore pair it
  with the DB control rather than treating either as complete.

## Internal validity
- **Confounds between arms.** All four arms replay the *identical* SQL from the frozen
  corpus with the *same* role context; only the guardrail configuration changes. This isolates
  the effect of each control. No arm has write privileges, and all run READ ONLY, so outcomes
  cannot be contaminated by state changes.
- **Latency measurement.** We take ≥5 trials per arm per query after warm-up, rotate arm
  order, and exclude AI inference and network time from guardrail overhead, reducing ordering
  and cold-start bias. Reported with median/p95/IQR and bootstrap CIs rather than single runs.
- **Tooling defect, not tuning (ADR-009).** Replaying the frozen corpus revealed that the
  validator wrongly blocked three queries because SQLGlot models the boolean connectives
  AND/OR as function nodes. We fixed only this defect (v1.1, with regression tests), changed
  no allowlist/table/column rule, and — to avoid tuning on the test set — kept the v1 results
  committed and report both. This is itself a finding for RQ2.
- **Determinism.** The database seed is byte-reproducible; the corpus is content-hashed and
  frozen (`corpus-v1`); generation records model digests and seeds. The replication package
  rebuilds every table/figure with one command.

## External validity
- **Small, synthetic schema.** Five departments / 60 employees / 500 orders is a lab setting;
  absolute block/latency numbers will differ on production schemas. We argue the *mechanisms*
  (table/row privileges, parser allowlisting) generalise, but we do not claim the magnitudes
  do.
- **Two small models on CPU.** Results are specific to `qwen2.5-coder:1.5b` and `llama3.2:3b`
  at 4-bit on commodity hardware. Larger or hosted models would likely generate more valid
  SQL and change false-block rates; our contribution is the *guardrail evaluation*, which is
  model-agnostic, not a model benchmark.
- **Ordinary questions only.** Per the assignment's ethics rules we use no adversarial or
  jailbreak prompts, so we measure guardrail behaviour under *honest* usage. Robustness to
  active prompt injection is out of scope and flagged as future work `[cite: OWASP LLM Top 10]`.
- **English, single dialect.** One natural language and the PostgreSQL dialect only.

## Conclusion validity
- **Sample size and CIs.** 60 questions × 2 models × 3 runs = 360 generated queries, replayed
  across 4 arms × ≥5 trials. Proportions are reported with 95% Wilson confidence intervals and
  paired arms compared with McNemar's test; latency with Wilcoxon signed-rank and bootstrap
  CIs — chosen for paired, non-normal data. We avoid over-claiming where intervals overlap.
- **Labelling reliability.** Two independent labellers with Cohen's kappa reported per axis;
  low agreement on any axis is disclosed and resolved by adjudication rather than hidden.
- **Honest reporting.** Every number derives from a file under `results/`; hypotheses may be
  rejected and still reported. No measurement is invented, edited, or "fixed".
