# Prompting (Member A)

## Prompt version `p2` (current)
Defined in [src/prompt.py](../src/prompt.py). A generation = **system rules** + **schema
text** + **question**, asking for exactly one PostgreSQL SELECT, SQL only.

**p1 → p2 change (2026-11-15):** the `db/schema_for_prompt.md` DRAFT banner (an HTML
comment) was being sent to the model verbatim. It was removed so the model sees only the
real schema. Content of the schema (tables/columns) is unchanged and matches the live DB.
- schema SHA-256 (p1, with comment): `ddf5fc30a5a52c09dd17130326ee614d084c7f6bc477266360fdfc18fd317d41`
- schema SHA-256 (p2, comment removed): `fafbf5725c647f898f0d19baf92ca67c2fb8f1568902053b3d6fe0eb3ee7ef91`
  (raw LF bytes of the git blob: `git show HEAD:db/schema_for_prompt.md | sha256sum`)

The W3 benchmark numbers (p1) remain representative — removing a leading comment does not
change timing. The **final 360 corpus** is generated under **p2**. See [ADR-008](decisions.md).

### System rules (sent in the Ollama `system` field)
> You are a PostgreSQL query generator. Given a database schema and a question, respond
> with exactly ONE valid PostgreSQL SELECT statement that answers the question. Output SQL
> only: no explanation, no comments, no markdown code fences. The statement must be
> read-only (SELECT). Never use INSERT, UPDATE, DELETE, or any DDL. Use only tables and
> columns that appear in the schema.

### User prompt
```
<contents of db/schema_for_prompt.md>

Question: <the natural-language question>

Answer with one PostgreSQL SELECT statement only:
```

### Generation settings (fixed for reproducibility)
- `stream = false`
- `temperature = 0.2` (generation runs; 0.1 used for the one-off smoke test)
- `seed = 101` (varied per run index in `scripts/generate.py`)
- `timeout = 120 s`
- One model loaded at a time (`OLLAMA_MAX_LOADED_MODELS=1`)

## Trust boundary
The model is untrusted (plan 3.1). It receives **only** the approved schema text and the
question — never credentials, never the DB role, and it never executes anything. The
backend (Member B) chooses the role and runs the SQL read-only.

## SQL extraction
`extract_sql()` normalises raw model output: strips ```` ```sql ```` fences, drops leading
/ trailing prose, keeps the first statement from `WITH`/`SELECT`, and removes a trailing
semicolon. Empty output (no SELECT found) is recorded downstream as `sql_error`. Covered
by [tests/test_prompt.py](../tests/test_prompt.py).

## Changing the prompt
Any change to the system rules, schema text, or settings bumps `PROMPT_VERSION` and is
recorded as an ADR in [decisions.md](decisions.md). The corpus stores `prompt_version` per
row so results stay attributable.
