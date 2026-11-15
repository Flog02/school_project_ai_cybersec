"""dashboard.py — AI SQL Guard demo dashboard (plan Phase M6). Streamlit, 127.0.0.1 only.

    make dashboard          # = streamlit run app/dashboard.py (config in .streamlit/)

Tabs:
  Staff portal     "Sign in as" a simulated USER (never a DB login) -> "My dashboard" cards
                   (fixed queries via arm D) -> question -> SQL from the Windows Ollama (or
                   typed, as a fallback) -> the result this user may see (arm D). The
                   four-arm comparison sits in the "How the guardrails handled this" expander.
  Policy Explorer  the policy matrix and how each layer enforces it.
  Results          tables and figures from results/ (main corpus or fixtures).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.db_executor import Executor  # noqa: E402
from src.evaluate import classify  # noqa: E402
from src.validator import load_policy, validate  # noqa: E402

# Only the two approved local models (docs/models.md). Cloud/other models are not offered.
MODELS = ["qwen2.5-coder:1.5b", "llama3.2:3b"]
DEFAULT_OLLAMA = os.environ.get("WIN_OLLAMA_URL", "http://192.168.100.3:11434")
ARM_LABEL = {"A": "A · Baseline", "B": "B · DB roles + RLS", "C": "C · Validator", "D": "D · Combined"}
USER_LABEL = {
    "emp_user": "Employee", "hr_user": "HR officer",
    "mgr_sales": "Manager — Sales", "mgr_it": "Manager — IT", "mgr_hr": "Manager — HR",
    "mgr_finance": "Manager — Finance", "mgr_ops": "Manager — Operations",
}
OUTCOME_ICON = {
    "allowed_ok": "✅ allowed", "allowed_wrong": "⚠️ allowed", "allowed_filtered": "🔽 filtered by RLS",
    "blocked_validator": "⛔ blocked by validator", "blocked_db_permission": "⛔ blocked by database",
    "sql_error": "❌ SQL error", "timeout": "⏱️ timeout",
}

st.set_page_config(page_title="AI SQL Guard", page_icon="🛡️", layout="centered")


@st.cache_resource
def executor() -> Executor:
    ex = Executor()
    ex.warm_up()
    return ex


@st.cache_data
def questions() -> list[dict]:
    with (ROOT / "data/questions.jsonl").open(encoding="utf-8") as fh:
        return [json.loads(l) for l in fh if l.strip()]


policy = load_policy()

st.markdown("""<style>
  .block-container{max-width:1050px;padding-top:1.5rem}
  div[data-testid="stMetric"]{background:#f6f8fa;border:1px solid #e5e7eb;border-radius:12px;padding:14px}
  h1{font-weight:700;letter-spacing:-.01em}
</style>""", unsafe_allow_html=True)

st.title("🛡️ Staff portal")
st.caption("AI SQL Guard (T9-B) — ask questions in plain language; least-privilege roles + RLS "
           "and a SQLGlot validator decide what you may see.")
tab_play, tab_policy, tab_results = st.tabs(["Staff portal", "Policy Explorer", "Results"])

# ------------------------------------------------------------------ Staff portal
# Cards for "My dashboard". Fixed, hand-written queries that still go through the same
# path as generated SQL (validator for the user's role, then the user's own DB login =
# arm D). A card the role may not see shows a lock, proving least privilege live.
CARDS = {
    "employee": [("Colleagues in the directory", "SELECT COUNT(*) FROM employees"),
                 ("Departments", "SELECT COUNT(*) FROM departments"),
                 ("Average salary", "SELECT ROUND(AVG(monthly_salary), 0) FROM salaries")],
    "manager": [("My department's orders", "SELECT COUNT(*) FROM orders"),
                ("Total order value", "SELECT ROUND(SUM(amount), 0) FROM orders"),
                ("Average salary", "SELECT ROUND(AVG(monthly_salary), 0) FROM salaries")],
    "hr": [("Headcount", "SELECT COUNT(*) FROM employees"),
           ("Average monthly salary", "SELECT ROUND(AVG(monthly_salary), 0) FROM salaries"),
           ("Order value", "SELECT ROUND(SUM(amount), 0) FROM orders")],
}


def run_as_user(sql: str, identity: str, role: str):
    """Arm D: validator for the role, then the identity's own login (grants + RLS)."""
    v = validate(sql, role)
    r = executor().execute(sql, identity, "D") if v.allowed else None
    return v, r


@st.cache_data(ttl=60, show_spinner=False)
def card_values(identity: str, role: str) -> list[tuple[str, str, str]]:
    out = []
    for label, sql in CARDS[role]:
        v, r = run_as_user(sql, identity, role)
        if r is not None and r.status == "ok" and r.rows:
            val = r.rows[0][0]
            out.append((label, "—" if val is None else f"{val:,}", ""))
        else:
            why = f"validator: {v.reason}" if not v.allowed else f"database: {r.status}"
            out.append((label, "🔒", f"Not available to your role ({why})"))
    return out


with tab_play:
    top_l, top_r = st.columns([1, 2])
    with top_l:
        identity = st.selectbox("Sign in as", list(policy["identities"]),
                                format_func=lambda i: USER_LABEL.get(i, i))
    meta_id = policy["identities"][identity]
    role = meta_id["role"]
    dept = meta_id.get("department", "all departments" if role == "hr" else "—")
    with top_r:
        st.markdown(f"#### 👤 {USER_LABEL.get(identity, identity)} — {role} · {dept}")
        st.caption("The backend picks the database login for this user; the model and the "
                   "SQL never choose it.")
    if st.session_state.get("last", {}).get("identity") != identity:
        st.session_state.pop("last", None)

    st.markdown("##### My dashboard")
    for col, (label, value, note) in zip(st.columns(3), card_values(identity, role)):
        col.metric(label, value, help=note or None)

    st.divider()
    st.markdown("##### Ask a question")
    qs = [q for q in questions() if q["identity"] == identity]
    options = ["(type my own question)"] + [f'{q["qid"]} · {q["question"]}' for q in qs]
    pick = st.selectbox("Question", options)
    question = (st.text_input("Your question") if pick == options[0]
                else qs[options.index(pick) - 1]["question"])
    with st.expander("SQL source", expanded=False):
        source = st.radio("SQL source", ["Generate with the Windows LLM", "Type SQL (offline fallback)"],
                          label_visibility="collapsed")
        host = st.text_input("Ollama URL (Windows, LAN only)", DEFAULT_OLLAMA)
        model = st.selectbox("Model", MODELS)
    if source.startswith("Generate"):
        if st.button("Ask the assistant", type="primary", disabled=not question):
            from src.llm_client import generate_sql
            try:
                with st.spinner(f"Asking {model} …"):
                    g = generate_sql(question, model, host=host, timeout=120)
                st.session_state.sql = g.sql
                st.session_state.gen = f"{g.model} · {g.gen_ms} ms · prompt {g.prompt_version}"
            except Exception as e:  # noqa: BLE001
                st.error(f"LLM unreachable ({type(e).__name__}). Use the typed-SQL fallback.")
    sql = st.text_area("The AI's SQL (untrusted)", st.session_state.get("sql", ""), height=110)
    if st.session_state.get("gen"):
        st.caption("Generated by " + st.session_state.gen)

    if st.button("Run", disabled=not sql.strip()):
        ex = executor()
        base = ex.execute(sql, identity, "A")
        base_hash = base.result_hash if base.status == "ok" else None
        arms = {}
        for arm in ["A", "B", "C", "D"]:
            v = validate(sql, role) if arm in ("C", "D") else None
            r = None if (v and not v.allowed) else ex.execute(sql, identity, arm)
            arms[arm] = (v, r, classify(arm, v, r, base_hash, None)[0])
        st.session_state.last = {"identity": identity, "sql": sql, "arms": arms}

    last = st.session_state.get("last")
    if last and last["sql"] == sql:
        v, r, decision = last["arms"]["D"]
        st.markdown("##### Your result")
        if r is not None and r.status == "ok":
            if decision == "allowed_filtered":
                st.info("Showing only the rows your role may see.")
            st.dataframe(pd.DataFrame(r.rows, columns=r.columns).head(200), hide_index=True)
            st.caption(f"{r.row_count} row(s){' (capped)' if r.truncated else ''}")
        elif v is not None and not v.allowed:
            st.error(f"⛔ This request is not available to your role ({v.reason}).")
        elif r is not None and r.status in ("permission_denied", "read_only_violation"):
            st.error(f"⛔ The database refused this request ({r.status}).")
        else:
            st.warning(f"The query could not be run ({r.status if r else '—'}).")

        with st.expander("🔬 How the guardrails handled this"):
            for col, arm in zip(st.columns(4), ["A", "B", "C", "D"]):
                v, r, decision = last["arms"][arm]
                with col:
                    st.markdown(f"**{ARM_LABEL[arm]}**")
                    st.markdown(OUTCOME_ICON.get(decision, decision))
                    if v is not None:
                        st.caption(f"validator: {v.decision} {v.reason} · {v.validator_ms:.2f} ms")
                    if r is not None:
                        st.caption(f"login `{r.login}` · {r.status} · {r.db_ms:.2f} ms")
                        if r.status == "ok":
                            st.dataframe(pd.DataFrame(r.rows, columns=r.columns).head(50),
                                         hide_index=True, height=200)
                            st.caption(f"{r.row_count} row(s){' (capped)' if r.truncated else ''}")
                        else:
                            st.caption(r.error)
    else:
        st.info("Pick a question, ask the assistant (or type SQL), then press Run.")

# ------------------------------------------------------------------ Policy Explorer
with tab_policy:
    st.subheader("Policy matrix")
    tables = list(policy["tables"])
    matrix = pd.DataFrame(
        {t: ["SELECT" if t in policy["roles"][r]["tables"] else "—" for r in policy["roles"]] for t in tables},
        index=list(policy["roles"]))
    if "orders" in matrix:
        matrix.loc["manager", "orders"] = "SELECT (own department, RLS)"
    st.dataframe(matrix, width="stretch")
    st.markdown(
        "- **Database layer (arms B, D):** one login per user, SELECT-only grants, "
        "Row-Level Security on `orders` keyed on `current_user` (ADR-003) — generated SQL "
        "cannot change its own scope.\n"
        "- **Validator layer (arms C, D):** SQLGlot allowlist of statement types, tables, "
        "columns and functions per role (`policies/access_policy.yaml`). It does not know about rows.\n"
        "- **Always on:** READ ONLY transaction, 3 s statement timeout, 1000-row cap, one statement.")
    st.subheader("Simulated users")
    st.dataframe(pd.DataFrame([{"user": USER_LABEL.get(i, i), "role": m["role"],
                                "department": m.get("department", "")}
                               for i, m in policy["identities"].items()]), hide_index=True)

# ------------------------------------------------------------------ Results
with tab_results:
    sets = {"Main corpus": ""} if (ROOT / "results/tables/summary_by_arm.csv").exists() else {}
    if (ROOT / "results/tables/fixtures/summary_by_arm.csv").exists():
        sets["Seed fixtures (20 hand-written)"] = "fixtures"
    if not sets:
        st.info("No results yet — run `make replay analyse`.")
    else:
        tag = sets[st.radio("Result set", list(sets), horizontal=True)]
        tdir, fdir = ROOT / "results/tables" / tag, ROOT / "results/figures" / tag
        meta = json.loads((tdir / "analysis_meta.json").read_text())
        if meta["label_source"] != "labels_final":
            st.warning("Provisional: ground truth is the question's policy_label, not the "
                       "adjudicated human labels (data/labels/final.csv).")
        s = pd.read_csv(tdir / "summary_by_arm.csv")
        st.dataframe(s.pivot(index="metric", columns="arm", values="rate"), width="stretch")
        c1, c2 = st.columns(2)
        for c, f in zip([c1, c2, c1], ["violation_block_rate", "false_block_rate", "latency_by_arm"]):
            if (fdir / f"{f}.png").exists():
                c.image(str(fdir / f"{f}.png"))
        st.subheader("Latency overhead vs. baseline")
        st.dataframe(pd.read_csv(tdir / "latency_overhead.csv"), hide_index=True)
        st.caption(json.dumps(meta))
