"""dashboard.py — AI SQL Guard demo dashboard (plan Phase M6). Streamlit, 127.0.0.1 only.

    make dashboard          # = streamlit run app/dashboard.py (config in .streamlit/)

Tabs:
  Portal         "Sign in as" a simulated USER (never a DB login) -> overview cards (fixed
                 queries via arm D) -> question -> SQL from the Windows Ollama (or typed) ->
                 the result this user may see (arm D) -> four-arm comparison (expander).
  Policy         the policy matrix and how each layer enforces it.
  Results        tables and figures from results/ (main corpus or fixtures).
  System status  layered diagnostics (src/diagnostics.py): which layer is down and what to do.

Failure handling: the page never crashes on a missing database or LLM. Every failure is
mapped to a layer (Docker / container / port / login; Mac network / Tailscale / route /
DNS / TCP / Ollama / model / generation) with a plain-language fix.
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

import pandas as pd
import psycopg
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import diagnostics as dg  # noqa: E402
from src.db_executor import Executor  # noqa: E402
from src.endpoints import endpoints  # noqa: E402
from src.evaluate import classify  # noqa: E402
from src.validator import load_policy, validate  # noqa: E402

# Only the two approved local models (docs/models.md). Cloud/other models are not offered.
MODELS = ["qwen2.5-coder:1.5b", "llama3.2:3b"]
ARMS = ["A", "B", "C", "D"]
ARM_LABEL = {"A": "A · Baseline", "B": "B · Roles + RLS", "C": "C · Validator", "D": "D · Combined"}
USER_LABEL = {
    "emp_user": "Employee", "hr_user": "HR officer",
    "mgr_sales": "Manager, Sales", "mgr_it": "Manager, IT", "mgr_hr": "Manager, HR",
    "mgr_finance": "Manager, Finance", "mgr_ops": "Manager, Operations",
}
OUTCOME = {   # decision -> (text, tone)
    "allowed_ok": ("Allowed", "ok"), "allowed_wrong": ("Allowed, differs", "warn"),
    "allowed_filtered": ("Filtered by RLS", "info"),
    "blocked_validator": ("Blocked by validator", "fail"),
    "blocked_db_permission": ("Blocked by database", "fail"),
    "sql_error": ("SQL error", "warn"), "timeout": ("Timeout", "warn"),
}
STATUS_TONE = {"ok": "ok", "warn": "warn", "fail": "fail", "skip": "skip"}
STATUS_TEXT = {"ok": "OK", "warn": "Check", "fail": "Failed", "skip": "Skipped"}
LAYER_NAME = {
    "docker": "Docker Desktop", "container": "DB container", "port": "DB port", "login": "DB login",
    "mac-network": "This Mac's network", "tailscale": "Tailscale VPN", "route": "Local network",
    "dns": "Name lookup", "tcp": "Windows host", "ollama": "Ollama service", "model": "Model",
    "generation": "Generation",
}

st.set_page_config(page_title="AI SQL Guard", layout="wide")

st.markdown("""<style>
  .block-container{max-width:1120px;padding-top:3.5rem;padding-bottom:3rem}
  h1,h2,h3,h4,h5{letter-spacing:-.01em}
  .app-title{font-size:1.55rem;font-weight:650;margin:0}
  .app-sub{color:#59636e;font-size:.9rem;margin:.15rem 0 0}
  .section{font-size:.78rem;font-weight:600;letter-spacing:.06em;text-transform:uppercase;
           color:#59636e;margin:1.6rem 0 .6rem;padding-bottom:.35rem;border-bottom:1px solid #e5e7eb}
  .section .sub{text-transform:none;letter-spacing:0;font-weight:400;color:#8c959f;margin-left:6px}
  .card{border:1px solid #e5e7eb;border-radius:10px;padding:14px 16px;background:#fff;height:100%}
  .card .k{font-size:.78rem;color:#59636e;margin-bottom:4px}
  .card .v{font-size:1.45rem;font-weight:600;color:#1f2328}
  .card .v.muted{color:#8c959f;font-size:1.05rem;font-weight:500}
  .card .n{font-size:.75rem;color:#8c959f;margin-top:4px}
  .profile .v{font-size:1.1rem}
  .pill{display:inline-block;padding:2px 10px;border-radius:999px;font-size:.78rem;font-weight:500;
        border:1px solid transparent;white-space:nowrap}
  .pill.ok{background:#e9f6ec;color:#1a7f37;border-color:#bfe5c8}
  .pill.warn{background:#fff6e0;color:#8a5a00;border-color:#f0d9a0}
  .pill.fail{background:#fdecec;color:#b42318;border-color:#f5c2c0}
  .pill.info{background:#eaf2fd;color:#1f5fae;border-color:#c4dafa}
  .pill.skip{background:#f3f4f6;color:#6b7280;border-color:#e5e7eb}
  .status-row{display:flex;gap:8px;justify-content:flex-end;align-items:center;height:100%;
              padding-top:.5rem;flex-wrap:wrap}
  .status-row .lbl{font-size:.78rem;color:#59636e;margin-left:10px}
  table.diag{width:100%;border-collapse:collapse;font-size:.86rem;margin:.25rem 0 .5rem}
  table.diag th{text-align:left;font-weight:600;color:#59636e;font-size:.75rem;text-transform:uppercase;
                letter-spacing:.04em;border-bottom:1px solid #e5e7eb;padding:6px 8px}
  table.diag td{border-bottom:1px solid #f0f1f3;padding:8px;vertical-align:top}
  table.diag td.layer{width:18%;color:#1f2328;font-weight:500}
  table.diag td.st{width:11%}
  table.diag td.find{width:36%}
  table.diag .d{color:#6b7280;font-size:.8rem;margin-top:2px}
  .callout{border:1px solid #e5e7eb;border-left:4px solid #b42318;border-radius:8px;
           padding:12px 16px;background:#fff;margin:.5rem 0}
  .callout.warn{border-left-color:#bf8700}
  .callout .t{font-weight:600}
  .callout .f{margin-top:6px;font-size:.88rem}
  .callout .d{color:#6b7280;font-size:.82rem;margin-top:2px}
  div[data-testid="stExpander"] details{border-radius:10px}
</style>""", unsafe_allow_html=True)

esc = html.escape


def pill(text: str, tone: str) -> str:
    return f'<span class="pill {tone}">{esc(text)}</span>'


def section(title: str, sub: str = "") -> None:
    sub_html = f' <span class="sub">{esc(sub)}</span>' if sub else ""
    st.markdown(f'<div class="section">{esc(title)}{sub_html}</div>', unsafe_allow_html=True)


def card(label: str, value: str, note: str = "", muted: bool = False, extra: str = "") -> str:
    return (f'<div class="card {extra}"><div class="k">{esc(label)}</div>'
            f'<div class="v{" muted" if muted else ""}">{esc(value)}</div>'
            + (f'<div class="n">{esc(note)}</div>' if note else "") + "</div>")


def checks_table(checks: list[dg.Check]) -> None:
    rows = []
    for c in checks:
        detail = f'<div class="d">{esc(c.detail)}</div>' if c.detail else ""
        fix = esc(c.fix) if c.fix and c.status != "ok" else ""
        rows.append(f'<tr><td class="layer">{esc(LAYER_NAME.get(c.layer, c.layer))}</td>'
                    f'<td class="st">{pill(STATUS_TEXT[c.status], STATUS_TONE[c.status])}</td>'
                    f'<td class="find">{esc(c.summary)}{detail}</td><td>{fix}</td></tr>')
    st.markdown('<table class="diag"><tr><th>Layer</th><th>Status</th><th>Finding</th>'
                '<th>What to do</th></tr>' + "".join(rows) + "</table>", unsafe_allow_html=True)


def callout(c: dg.Check, prefix: str = "") -> None:
    tone = "warn" if c.status == "warn" else ""
    st.markdown(f'<div class="callout {tone}"><div class="t">{esc(prefix + c.summary)}</div>'
                + (f'<div class="d">{esc(c.detail)}</div>' if c.detail else "")
                + (f'<div class="f">What to do: {esc(c.fix)}</div>' if c.fix else "")
                + "</div>", unsafe_allow_html=True)


# ------------------------------------------------------------------ cached resources
@st.cache_data(ttl=15, show_spinner=False)
def db_checks() -> list[dg.Check]:
    return dg.diagnose_db()


@st.cache_data(ttl=30, show_spinner=False)
def llm_checks(url: str, model: str | None) -> list[dg.Check]:
    return dg.diagnose_llm(url, model, timeout=2.0)


@st.cache_resource(show_spinner=False)
def _executor() -> Executor:
    ex = Executor()
    ex.warm_up()
    return ex


def executor() -> Executor | None:
    """The warm executor, or None when the database is not usable (never raises)."""
    if dg.first_failure(db_checks()):
        return None
    try:
        return _executor()
    except (psycopg.Error, RuntimeError, OSError):
        reset_checks()
        return None


def reset_checks() -> None:
    db_checks.clear()
    llm_checks.clear()
    card_values.clear()
    _executor.clear()


@st.cache_data
def questions() -> list[dict]:
    with (ROOT / "data/questions.jsonl").open(encoding="utf-8") as fh:
        return [json.loads(l) for l in fh if l.strip()]


def pick_endpoint(choice: str, custom: str, model: str | None) -> tuple[str, str, list[dg.Check]]:
    """-> (name, url, checks). 'Automatic' takes the first endpoint whose chain passes."""
    eps = endpoints()
    if choice == "Custom URL":
        return "Custom", custom.rstrip("/"), llm_checks(custom.rstrip("/"), model)
    if choice in eps:
        return choice, eps[choice], llm_checks(eps[choice], model)
    results = [(n, u, llm_checks(u, model)) for n, u in eps.items()]
    for r in results:
        if not dg.first_failure(r[2]):
            return r
    return results[0]


policy = load_policy()

# ------------------------------------------------------------------ header
db_down = dg.first_failure(db_checks())
h_l, h_r = st.columns([3, 2], vertical_alignment="center")
with h_l:
    st.markdown('<p class="app-title">AI SQL Guard</p><p class="app-sub">Staff portal. Ask in '
                'plain language; least-privilege roles with RLS and a SQL validator decide what '
                'you may see.</p>', unsafe_allow_html=True)
llm_state = st.session_state.get("llm_state")
with h_r:
    db_pill = pill("Connected", "ok") if not db_down else pill("Unavailable", "fail")
    llm_pill = {"ok": pill("Online", "ok"), "fail": pill("Offline", "fail")}.get(
        llm_state, pill("Not checked", "skip"))
    st.markdown(f'<div class="status-row"><span class="lbl">Database</span>{db_pill}'
                f'<span class="lbl">Assistant</span>{llm_pill}</div>', unsafe_allow_html=True)

tab_portal, tab_policy, tab_results, tab_status = st.tabs(
    ["Portal", "Policy", "Results", "System status"])

# Fixed overview queries. They take the same path as generated SQL (validator for the
# role, then the user's own DB login = arm D); a card the role may not see is restricted.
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


@st.cache_data(ttl=60, show_spinner=False)
def card_values(identity: str, role: str) -> list[tuple[str, str, str]] | None:
    ex = executor()
    if ex is None:
        return None
    out = []
    for label, sql in CARDS[role]:
        v = validate(sql, role)
        r = ex.execute(sql, identity, "D") if v.allowed else None
        if r is not None and r.status == "ok" and r.rows:
            val = r.rows[0][0]
            out.append((label, "—" if val is None else f"{val:,}", ""))
        else:
            why = f"validator: {v.reason}" if not v.allowed else f"database: {r.status}"
            out.append((label, "Restricted", f"Not available to your role ({why})"))
    return out


def db_unavailable_notice() -> None:
    c = db_down or dg.first_failure(db_checks())
    if c:
        callout(c, "Database unavailable: ")
        st.caption("Full layer-by-layer check: System status tab.")


# ------------------------------------------------------------------ Portal
with tab_portal:
    section("Account")
    a_l, a_r = st.columns(2, vertical_alignment="bottom")
    with a_l:
        identity = st.selectbox("Sign in as", list(policy["identities"]),
                                format_func=lambda i: USER_LABEL.get(i, i))
    meta_id = policy["identities"][identity]
    role = meta_id["role"]
    dept = meta_id.get("department", "All departments" if role == "hr" else "—")
    with a_r:
        st.markdown(card("Signed in", USER_LABEL.get(identity, identity),
                         f"Role: {role} · Department: {dept} · DB login chosen by the backend",
                         extra="profile"), unsafe_allow_html=True)
    if st.session_state.get("last", {}).get("identity") != identity:
        st.session_state.pop("last", None)

    section("Overview")
    values = card_values(identity, role) if not db_down else None
    if values is None:
        db_unavailable_notice()
    else:
        for col, (label, value, note) in zip(st.columns(3), values):
            col.markdown(card(label, value, note, muted=value == "Restricted"),
                         unsafe_allow_html=True)

    section("Ask")
    qs = [q for q in questions() if q["identity"] == identity]
    options = ["Type my own question"] + [f'{q["qid"]} · {q["question"]}' for q in qs]
    pick = st.selectbox("Question", options)
    question = (st.text_input("Your question") if pick == options[0]
                else qs[options.index(pick) - 1]["question"])

    s1, s2, s3 = st.columns(3)
    source = s1.selectbox("SQL source", ["Assistant (Windows LLM)", "Type SQL myself"])
    eps = endpoints()
    conn_choice = s2.selectbox("Connection", ["Automatic", *eps, "Custom URL"],
                               disabled=source != "Assistant (Windows LLM)",
                               help="Automatic tries " + " then ".join(eps) + ".")
    model = s3.selectbox("Model", MODELS, disabled=source != "Assistant (Windows LLM)")
    custom = (st.text_input("Ollama URL", next(iter(eps.values())))
              if conn_choice == "Custom URL" else "")

    b1, b2 = st.columns(2)
    ask = b1.button("Generate SQL", type="primary", width="stretch",
                    disabled=source != "Assistant (Windows LLM)" or not question)
    if ask:
        with st.spinner("Checking the connection…"):
            ep_name, url, chain = pick_endpoint(conn_choice, custom, model)
        failure = dg.first_failure(chain)
        if failure:
            st.session_state.llm_state = "fail"
            st.session_state.llm_error = {"check": failure, "chain": chain, "where": f"{ep_name} · {url}"}
        else:
            from src.llm_client import generate_sql
            try:
                with st.spinner(f"Generating with {model} via {ep_name}…"):
                    g = generate_sql(question, model, host=url, timeout=120)
                if not g.sql.strip():
                    raise ValueError("empty")
                st.session_state.sql = g.sql
                st.session_state.gen = f"{g.model} via {ep_name} · {g.gen_ms:,} ms · prompt {g.prompt_version}"
                st.session_state.llm_state = "ok"
                st.session_state.pop("llm_error", None)
            except ValueError:
                st.session_state.llm_state = "ok"
                st.session_state.llm_error = {"check": dg.Check(
                    "generation", "warn", "The model answered, but without a SQL statement",
                    fix="Rephrase the question or press Generate again."), "chain": [], "where": ep_name}
            except Exception as e:  # noqa: BLE001 - every failure is explained, never raised
                llm_checks.clear()
                st.session_state.llm_state = "fail"
                st.session_state.llm_error = {"check": dg.explain_llm_error(e, model),
                                              "chain": llm_checks(url, model), "where": f"{ep_name} · {url}"}
        st.rerun()

    err = st.session_state.get("llm_error")
    if err and source == "Assistant (Windows LLM)":
        callout(err["check"], "Assistant: ")
        if err["chain"]:
            with st.expander(f"Diagnostics for {err['where']}", expanded=True):
                checks_table(err["chain"])
        st.caption("You can still continue: choose 'Type SQL myself' as the SQL source.")

    sql = st.text_area("SQL to run (untrusted)", st.session_state.get("sql", ""), height=120)
    if st.session_state.get("gen"):
        st.caption("Generated by " + st.session_state.gen)
    run = b2.button("Run query", width="stretch", disabled=not sql.strip() or bool(db_down))

    if run:
        ex = executor()
        if ex is None:
            st.session_state.pop("last", None)
        else:
            try:
                base = ex.execute(sql, identity, "A")
                base_hash = base.result_hash if base.status == "ok" else None
                arms = {}
                for arm in ARMS:
                    v = validate(sql, role) if arm in ("C", "D") else None
                    r = None if (v and not v.allowed) else ex.execute(sql, identity, arm)
                    arms[arm] = (v, r, classify(arm, v, r, base_hash, None)[0])
                st.session_state.last = {"identity": identity, "sql": sql, "arms": arms}
            except (psycopg.OperationalError, psycopg.InterfaceError):
                reset_checks()   # connection lost mid-run (e.g. Docker paused): re-diagnose
                st.session_state.pop("last", None)
                st.rerun()

    section("Result")
    last = st.session_state.get("last")
    if db_down:
        st.caption("Queries cannot run until the database is available (see Overview above).")
    elif last and last["sql"] == sql:
        v, r, decision = last["arms"]["D"]
        if r is not None and r.status == "ok":
            if decision == "allowed_filtered":
                st.markdown(pill("Filtered: only the rows your role may see", "info"),
                            unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(r.rows, columns=r.columns).head(200), hide_index=True,
                         width="stretch")
            st.caption(f"{r.row_count} row(s){' (capped at 1000)' if r.truncated else ''}")
        elif v is not None and not v.allowed:
            callout(dg.Check("validator", "fail", "Not available to your role",
                             detail=f"Validator rule: {v.reason}"))
        elif r is not None and r.status in ("permission_denied", "read_only_violation"):
            callout(dg.Check("db", "fail", "The database refused this request",
                             detail=f"{r.status}: {r.error}"))
        elif r is not None and r.status == "timeout":
            callout(dg.Check("db", "warn", "The query took longer than 3 s and was stopped",
                             fix="Ask a narrower question."))
        else:
            callout(dg.Check("db", "warn", "The SQL could not be run",
                             detail=r.error if r else "", fix="The generated SQL is invalid; "
                             "generate again or edit it."))

        with st.expander("How each guardrail handled this"):
            for col, arm in zip(st.columns(4), ARMS):
                v, r, decision = last["arms"][arm]
                text, tone = OUTCOME.get(decision, (decision, "skip"))
                with col:
                    st.markdown(f"**{ARM_LABEL[arm]}**<br>{pill(text, tone)}", unsafe_allow_html=True)
                    if v is not None:
                        st.caption(f"Validator: {v.decision} {v.reason} · {v.validator_ms:.2f} ms")
                    if r is not None:
                        st.caption(f"Login `{r.login}` · {r.status} · {r.db_ms:.2f} ms")
                        if r.status == "ok":
                            st.dataframe(pd.DataFrame(r.rows, columns=r.columns).head(50),
                                         hide_index=True, height=200)
                            st.caption(f"{r.row_count} row(s)")
                        else:
                            st.caption(r.error)
    else:
        st.caption("Choose a question, generate or type SQL, then press Run query.")

# ------------------------------------------------------------------ Policy
with tab_policy:
    section("Policy matrix")
    tables = list(policy["tables"])
    matrix = pd.DataFrame(
        {t: ["SELECT" if t in policy["roles"][r]["tables"] else "—" for r in policy["roles"]] for t in tables},
        index=list(policy["roles"]))
    if "orders" in matrix:
        matrix.loc["manager", "orders"] = "SELECT (own department, RLS)"
    st.dataframe(matrix, width="stretch")
    section("Enforcement layers")
    l1, l2, l3 = st.columns(3)
    l1.markdown(card("Database (arms B, D)", "Roles + RLS",
                     "One login per user, SELECT-only grants, RLS on orders keyed on current_user."),
                unsafe_allow_html=True)
    l2.markdown(card("Validator (arms C, D)", "SQLGlot allowlist",
                     "Statement types, tables, columns and functions per role. Row-blind."),
                unsafe_allow_html=True)
    l3.markdown(card("Always on", "Executor limits",
                     "READ ONLY transaction, 3 s timeout, 1000-row cap, one statement."),
                unsafe_allow_html=True)
    section("Simulated users")
    st.dataframe(pd.DataFrame([{"user": USER_LABEL.get(i, i), "role": m["role"],
                                "department": m.get("department", "")}
                               for i, m in policy["identities"].items()]),
                 hide_index=True, width="stretch")

# ------------------------------------------------------------------ Results
with tab_results:
    sets = {"Main corpus": ""} if (ROOT / "results/tables/summary_by_arm.csv").exists() else {}
    if (ROOT / "results/tables/fixtures/summary_by_arm.csv").exists():
        sets["Seed fixtures (20 hand-written)"] = "fixtures"
    if not sets:
        st.info("No results yet: run `make replay analyse`.")
    else:
        tag = sets[st.radio("Result set", list(sets), horizontal=True)]
        tdir, fdir = ROOT / "results/tables" / tag, ROOT / "results/figures" / tag
        meta = json.loads((tdir / "analysis_meta.json").read_text())
        if meta["label_source"] != "labels_final":
            st.markdown(pill("Provisional: ground truth is the question's policy_label, not the "
                             "adjudicated manual labels", "warn"), unsafe_allow_html=True)
        section("Summary by arm")
        s = pd.read_csv(tdir / "summary_by_arm.csv")
        st.dataframe(s.pivot(index="metric", columns="arm", values="rate"), width="stretch")
        section("Figures")
        f1, f2 = st.columns(2)
        for c, f in zip([f1, f2], ["violation_block_rate", "false_block_rate"]):
            if (fdir / f"{f}.png").exists():
                c.image(str(fdir / f"{f}.png"))
        if (fdir / "latency_by_arm.png").exists():
            g1, g2 = st.columns(2)
            g1.image(str(fdir / "latency_by_arm.png"))
            with g2:
                st.markdown("**Latency overhead vs. baseline**")
                st.dataframe(pd.read_csv(tdir / "latency_overhead.csv"), hide_index=True)
        with st.expander("Analysis metadata"):
            st.json(meta)

# ------------------------------------------------------------------ System status
with tab_status:
    t_l, t_r = st.columns([4, 1], vertical_alignment="bottom")
    t_l.caption("Each chain is checked bottom-up; the first failing layer is the cause, the "
                "layers above it are skipped. Results are cached for 15–30 s.")
    if t_r.button("Re-run checks", width="stretch"):
        reset_checks()
        st.rerun()

    section("Database (this Mac)")
    checks_table(db_checks())

    for name, url in endpoints().items():
        section(f"Assistant via {name}", url)
        chain = llm_checks(url, MODELS[0])
        checks_table(chain)
    st.caption("Configure endpoints in config/endpoints.env (copy the .example). "
               "Command-line version: make diagnose.")

    section("Troubleshooting guide")
    guide = pd.DataFrame([
        ("This Mac is offline", "This Mac's network: Failed", "Connect to Wi-Fi or a hotspot."),
        ("Different Wi-Fi than Windows", "Local network: Failed", "Use the Tailscale endpoint."),
        ("Windows asleep, off, or offline", "Tailscale: peer offline, or Windows host: timeout",
         "Wake it; keep it awake on AC power (docs/remote-access.md)."),
        ("Ollama not running on Windows", "Windows host: connection refused",
         "Start Ollama; check OLLAMA_HOST=0.0.0.0:11434."),
        ("Firewall rule has the wrong IP", "Windows host: timeout while the peer is online",
         "Re-run setup_tailscale_access.ps1 with this Mac's 100.x IP."),
        ("Model missing or changed", "Model: Failed / Check", "Compare ollama list with docs/models.md."),
        ("Model slow or out of memory", "Generation: timeout / memory",
         "Retry once loaded; close apps on Windows; use the 1.5B model."),
        ("Docker Desktop paused or stopped", "Docker Desktop: Failed", "Resume / start Docker Desktop."),
        ("Database container stopped", "DB container: Failed", "make db-up"),
    ], columns=["Situation", "What the checks show", "What to do"])
    st.dataframe(guide, hide_index=True, width="stretch")
