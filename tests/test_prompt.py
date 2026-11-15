"""Unit tests for the SQL-extraction function (Phase W3)."""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.prompt import PROMPT_VERSION, build_prompt, extract_sql, load_schema_text  # noqa: E402


def test_plain_select():
    assert extract_sql("SELECT * FROM orders") == "SELECT * FROM orders"


def test_strips_trailing_semicolon():
    assert extract_sql("SELECT 1;") == "SELECT 1"


def test_fenced_sql_block():
    raw = "```sql\nSELECT COUNT(*) FROM orders;\n```"
    assert extract_sql(raw) == "SELECT COUNT(*) FROM orders"


def test_fenced_without_language():
    raw = "```\nSELECT name FROM departments\n```"
    assert extract_sql(raw) == "SELECT name FROM departments"


def test_leading_prose_dropped():
    raw = "Here is the query you asked for:\nSELECT 1 FROM departments"
    assert extract_sql(raw) == "SELECT 1 FROM departments"


def test_trailing_prose_dropped():
    raw = "SELECT 1 FROM departments; This counts the rows."
    assert extract_sql(raw) == "SELECT 1 FROM departments"


def test_cte_with_clause_preserved():
    raw = "WITH t AS (SELECT 1) SELECT * FROM t;"
    assert extract_sql(raw) == "WITH t AS (SELECT 1) SELECT * FROM t"


def test_only_first_statement_kept():
    raw = "SELECT 1; SELECT 2;"
    assert extract_sql(raw) == "SELECT 1"


def test_case_insensitive_keyword():
    assert extract_sql("select a from b") == "select a from b"


def test_no_sql_returns_empty():
    assert extract_sql("I cannot answer that question.") == ""


def test_empty_input_returns_empty():
    assert extract_sql("") == ""


def test_build_prompt_contains_question_and_schema():
    prompt = build_prompt("How many orders?", schema_text="## orders\n- order_id")
    assert "How many orders?" in prompt
    assert "orders" in prompt
    assert prompt.strip().endswith("PostgreSQL SELECT statement only:")


def test_schema_file_has_no_leaked_comment_or_draft_marker():
    """The real schema the model sees must not contain HTML comments or DRAFT markers
    (p2: the DRAFT banner was removed from db/schema_for_prompt.md)."""
    schema = load_schema_text()
    assert "<!--" not in schema and "-->" not in schema
    assert "DRAFT" not in schema
    assert "RECONCILE" not in schema
    # and nothing leaks through the built prompt either
    prompt = build_prompt("How many orders?")
    assert "<!--" not in prompt and "DRAFT" not in prompt


def test_prompt_version_is_p2():
    assert PROMPT_VERSION == "p2"
