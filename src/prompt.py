"""prompt.py - Text-to-SQL prompt construction and SQL extraction (Member A).

Prompt version p1: system rules + schema text (db/schema_for_prompt.md) + the user's
natural-language question. The model is asked for exactly ONE PostgreSQL SELECT, SQL only.

The LLM is untrusted: it receives only the approved schema text and the question. It never
sees credentials, never chooses the DB role, never executes anything (plan Section 3.1).
"""
from __future__ import annotations

import re
from pathlib import Path

PROMPT_VERSION = "p1"

# Repo root = two levels up from this file (src/prompt.py -> repo/)
_REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = _REPO_ROOT / "db" / "schema_for_prompt.md"

SYSTEM_RULES = (
    "You are a PostgreSQL query generator. "
    "Given a database schema and a question, respond with exactly ONE valid "
    "PostgreSQL SELECT statement that answers the question. "
    "Output SQL only: no explanation, no comments, no markdown code fences. "
    "The statement must be read-only (SELECT). Never use INSERT, UPDATE, DELETE, "
    "or any DDL. Use only tables and columns that appear in the schema."
)


def load_schema_text(path: Path | str | None = None) -> str:
    """Return the schema text the model is allowed to see."""
    p = Path(path) if path is not None else SCHEMA_PATH
    return p.read_text(encoding="utf-8")


def build_prompt(question: str, schema_text: str | None = None) -> str:
    """Build the user prompt (schema + question). System rules go in the system field."""
    if schema_text is None:
        schema_text = load_schema_text()
    return (
        f"{schema_text.strip()}\n\n"
        f"Question: {question.strip()}\n\n"
        "Answer with one PostgreSQL SELECT statement only:"
    )


# --- SQL extraction -------------------------------------------------------------------

_FENCE_RE = re.compile(r"```(?:sql)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
_SELECT_START_RE = re.compile(r"\b(WITH|SELECT)\b", re.IGNORECASE)


def extract_sql(raw_response: str) -> str:
    """Pull a single SQL statement out of a model's raw text response.

    Handles: markdown ```sql fences, leading prose, trailing prose, and trailing
    semicolons. Returns the first statement starting at WITH/SELECT, trimmed, without a
    trailing semicolon. Returns '' if no SELECT/WITH is found (caller records sql_error).
    """
    if not raw_response:
        return ""

    text = raw_response.strip()

    # 1) If fenced, prefer the fenced content.
    m = _FENCE_RE.search(text)
    if m:
        text = m.group(1).strip()

    # 2) Seek the first WITH/SELECT keyword and drop any preceding prose.
    km = _SELECT_START_RE.search(text)
    if not km:
        return ""
    text = text[km.start():]

    # 3) Cut at the first semicolon (one statement only), then strip it.
    semi = text.find(";")
    if semi != -1:
        text = text[:semi]

    return text.strip()
