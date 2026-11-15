# Prompting (Member A)

## Prompt version `p1`
Defined in [src/prompt.py](../src/prompt.py). A generation = **system rules** + **schema
text** + **question**, asking for exactly one PostgreSQL SELECT, SQL only.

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
