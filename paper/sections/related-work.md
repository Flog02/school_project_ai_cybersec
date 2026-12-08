# Related Work  *(Member A — draft + source list to verify)*

> **IMPORTANT:** the references below are *candidate* real works chosen for relevance. Before
> submission, **verify each** (exact authors, year, venue, DOI) and confirm it says what we
> cite it for. Do not submit any citation you have not personally checked. The assignment
> requires ≥10 sources total and ≥5 peer-reviewed from 2019+. AI-assisted drafting is declared
> in the Acknowledgements.

## Narrative structure (4 threads → our gap)

### 1. Text-to-SQL and its evaluation
Neural and, more recently, LLM-based translation of natural-language questions to SQL has
matured from template/slot models to in-context and decomposed prompting. Benchmarks moved
from single-table (WikiSQL) to complex cross-domain schemas (Spider) and realistic,
value-grounded settings (BIRD). LLM approaches (prompting strategies such as DIN-SQL,
DAIL-SQL) report strong execution accuracy but are evaluated almost entirely on
**functional correctness**, not on what happens when a *wrong or over-broad* query reaches a
real database under real privileges. *This is the gap on the output side.*

- `[verify]` Zhong, Xiong, Socher — *Seq2SQL / WikiSQL*, 2017.
- `[verify]` Yu et al. — *Spider: A Large-Scale Dataset for Complex Cross-Domain Text-to-SQL*, EMNLP 2018.
- `[verify]` Rajkumar, Li, Bahdanau — *Evaluating the Text-to-SQL Capabilities of LLMs*, arXiv 2022.
- `[verify]` Pourreza, Rafiei — *DIN-SQL: Decomposed In-Context Learning of Text-to-SQL*, NeurIPS 2023.
- `[verify]` Gao et al. — *Text-to-SQL Empowered by LLMs (DAIL-SQL)*, VLDB 2024.
- `[verify]` Li et al. — *BIRD: Can LLMs Already Serve as a Database Interface?*, NeurIPS 2023.

### 2. Security of LLM-integrated applications
A parallel line of work shows LLM-integrated apps inherit new attack surface: prompt
injection (direct and indirect) can steer model output, and when that output is executed
(SQL, shell, API calls) it becomes a classic injection/authorization problem. Pedro et al.
specifically connect prompt injection to SQL injection in LLM-integrated web apps. Industry
guidance (OWASP Top 10 for LLM Applications) codifies "insecure output handling" and
"excessive agency". Most of this work studies *attacks*; comparatively little **measures
deployable database-side controls** under ordinary (non-adversarial) usage. *This is the gap
on the control side, and motivates our ethics-constrained, honest-usage setting.*

- `[verify]` OWASP — *Top 10 for LLM Applications*, 2023/2025 (standard, non-peer-reviewed).
- `[verify]` Greshake et al. — *Not What You've Signed Up For: Indirect Prompt Injection*, AISec 2023.
- `[verify]` Perez, Ribeiro — *Ignore Previous Prompt*, 2022.
- `[verify]` Pedro et al. — *From Prompt Injections to SQL Injection Attacks in LLM-Integrated Web Apps*, 2023.

### 3. Database-side access control: least privilege, RLS, and query validation
The principle of least privilege is foundational (Saltzer & Schroeder). PostgreSQL provides
role-based privileges and Row-Level Security as in-DBMS enforcement; hardening guidance
(CIS PostgreSQL Benchmark) and secure-development frameworks (NIST SSDF, SP 800-218) place
these as standard controls. Separately, query-rewriting/allowlisting and parser-based
validation are long-standing defences against SQL injection (CWE-89) and broken authorization
(CWE-285). *What is missing is a head-to-head, measured comparison of these two controls — and
their combination — specifically for LLM-generated SQL.*

- `[verify]` Saltzer, Schroeder — *The Protection of Information in Computer Systems*, Proc. IEEE 1975.
- `[verify]` PostgreSQL Global Dev. Group — *PostgreSQL 17 Documentation: Row Security Policies* (primary source).
- `[verify]` CIS — *PostgreSQL Benchmark* (current version).
- `[verify]` NIST — *SP 800-218 Secure Software Development Framework*.
- `[verify]` MITRE — *CWE-89 (SQL Injection)*, *CWE-285 (Improper Authorization)*.
- `[verify]` SQLGlot — tool/library reference (for the validator implementation).

### 4. The gap we address
Prior work evaluates Text-to-SQL for *correctness* and studies LLM *attacks*, but rarely
**measures how well standard, deployable guardrails reduce policy violations from
LLM-generated SQL, and at what latency cost**, under ordinary usage. We contribute a
reproducible comparison of (i) least-privilege roles + RLS, (ii) a SQLGlot allowlist, and
(iii) their combination, over a frozen 360-query corpus, reporting violation block rates,
false-block rates, and latency overhead with confidence intervals and paired tests — plus a
concrete demonstration (ADR-009) that parser-based validators are brittle to parser-library
modelling choices.

## Mapping to standards (for the paper's required mapping section)
- **OWASP (LLM):** Insecure Output Handling, Excessive Agency → our validator + least
  privilege. **OWASP (Web):** Injection.
- **CWE-89** (SQL Injection), **CWE-285** (Improper Authorization) → the violation classes we
  measure.
- **CIS PostgreSQL Benchmark** → roles, `REVOKE … PUBLIC`, RLS configuration.
- **NIST SSDF (SP 800-218)** → "produce well-secured software"; our test/verify gates.
