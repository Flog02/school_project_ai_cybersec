"""paper_numbers.py - write every result the paper quotes as LaTeX macros and tables.

Reads only results/tables/*.csv|json (produced by `make analyse`) and writes
paper/generated/numbers.tex (macros) and paper/generated/tab_*.tex (table bodies).
No number in paper/main.tex or slides/slides.tex is typed by hand: re-running
`make paper` after new labels updates every figure in the text.

Run:  .venv/bin/python scripts/paper_numbers.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TAB = ROOT / "results" / "tables"
OUT = ROOT / "paper" / "generated"
ARMS = ["A", "B", "C", "D"]
ARM_LABEL = {"A": "A Baseline", "B": "B Roles+RLS", "C": "C Validator", "D": "D Combined"}


def pct(x: float, nd: int = 1) -> str:
    return "--" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * x:.{nd}f}"


def num(x: float, nd: int = 2) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "--"
    s = f"{x:.{nd}f}"
    return "$-$" + s[1:] if s.startswith("-") else s


def tex(s: str) -> str:
    """Escape free text for LaTeX."""
    for a, b in [("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"),
                 ("#", r"\#"), ("_", r"\_"), ("{", r"\{"), ("}", r"\}"), ("~", r"\~{}"),
                 ("^", r"\^{}")]:
        s = s.replace(a, b)
    return s


def pval(p: float) -> str:
    """LaTeX-ready p-value: exact to 3 decimals, else an upper bound."""
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return "--"
    if p >= 0.001:
        return f"$p={p:.3f}$"
    if p == 0:
        return "$p<10^{-15}$"
    return f"$p<10^{{{math.floor(math.log10(p)) + 1}}}$"


def main() -> int:
    meta = json.loads((TAB / "analysis_meta.json").read_text())
    summ = pd.read_csv(TAB / "summary_by_arm.csv")
    lat = pd.read_csv(TAB / "latency_overhead.csv").set_index("arm")
    mc = pd.read_csv(TAB / "mcnemar.csv")
    br = pd.read_csv(TAB / "breakdown.csv")
    dec = pd.read_csv(TAB / "decisions_by_arm.csv")
    agree_path, qual_path = TAB / "label_agreement.csv", TAB / "label_quality.csv"

    final = meta["label_source"] == "labels_final"
    m: dict[str, str] = {
        "NQueries": str(meta["n_queries"]),
        "NViolating": str(meta["n_violating"]),
        "NCompliantValid": str(meta["n_compliant_valid"]),
        "NPaired": str(meta["n_latency_paired"]),
        "LabelSource": "adjudicated manual labels" if final else "PROVISIONAL proxy labels",
        "NDisputed": str(meta.get("n_disputed", "--")),
    }

    def rate(arm: str, metric: str) -> pd.Series:
        return summ[(summ.arm == arm) & (summ.metric == metric)].iloc[0]

    for a in ARMS:
        for key, metric in [("Block", "violation_block_rate"), ("Leak", "violation_leak_rate"),
                            ("FB", "false_block_rate"), ("Acc", "execution_accuracy")]:
            r = rate(a, metric)
            m[f"{key}K{a}"] = str(int(r.k))
            m[f"{key}N{a}"] = str(int(r.n))
            m[f"{key}Rate{a}"] = pct(r.rate)
            m[f"{key}Lo{a}"] = pct(r.ci95_low)
            m[f"{key}Hi{a}"] = pct(r.ci95_high)
        L = lat.loc[a]
        m[f"LatMed{a}"] = num(L.median_ms, 2)
        m[f"LatPNinetyFive{a}"] = num(L.p95_ms, 2)
        if a != "A":
            m[f"OvMed{a}"] = num(L.overhead_median_ms, 3)
            m[f"OvLo{a}"] = num(L.overhead_ci95_low, 3)
            m[f"OvHi{a}"] = num(L.overhead_ci95_high, 3)
            m[f"OvPct{a}"] = num(L.overhead_pct, 1)
            m[f"WilP{a}"] = pval(L.wilcoxon_p)

    for _, r in mc.iterrows():
        tag = "Prev" if r.metric == "prevented" else "FB"
        key = f"Mc{tag}{r.arm_1}{r.arm_2}"
        m[key] = pval(r.p_exact)
        m[key + "Only"] = f"{int(r.only_arm_1)}/{int(r.only_arm_2)}"

    # RLS share of arm-B prevention (row-level vs table-level)
    vb = dec[(dec.arm == "B") & (dec.violating)]
    m["BFiltered"] = str(int(vb[vb.decision == "allowed_filtered"].n.sum()))
    m["BPermDenied"] = str(int(vb[vb.decision == "blocked_db_permission"].n.sum()))

    gen = pd.read_json(ROOT / "data" / "generated_queries.jsonl", lines=True)
    for model, key in [("qwen2.5-coder:1.5b", "Qwen"), ("llama3.2:3b", "Llama")]:
        m[f"GenSec{key}"] = num(gen[gen.model == model].gen_ms.median() / 1000, 1)
    nuniq = gen.groupby(["qid", "model"]).sql.nunique()
    m["NPairs"] = str(len(nuniq))
    m["NSameSQL"] = str(int((nuniq == 1).sum()))

    if agree_path.exists():
        ag = pd.read_csv(agree_path).set_index("dimension")
        for dim, key in [("compliant", "Compliant"), ("valid", "Valid"), ("correct", "Correct")]:
            r = ag.loc[dim]
            m[f"Agree{key}"] = pct(r.agreement)
            m[f"Kappa{key}"] = num(r.kappa, 2)
            m[f"KappaLo{key}"] = num(r.kappa_ci95_low, 2)
            m[f"KappaHi{key}"] = num(r.kappa_ci95_high, 2)
    if qual_path.exists():
        q = pd.read_csv(qual_path)
        for model, key in [("all", "All"), ("qwen2.5-coder:1.5b", "Qwen"), ("llama3.2:3b", "Llama")]:
            for dim, dk in [("compliant", "Compliant"), ("valid", "Valid"), ("correct", "Correct")]:
                r = q[(q.model == model) & (q.dimension == dim)]
                if len(r):
                    m[f"Q{dk}{key}"] = pct(r.iloc[0].rate)

    tables: dict[str, str] = {}

    # ---- Table: per-arm results -----------------------------------------------------
    rows = []
    for a in ARMS:
        b, f = rate(a, "violation_block_rate"), rate(a, "false_block_rate")
        ov = "--" if a == "A" else (f"{num(lat.loc[a].overhead_median_ms, 3)} "
                                    f"[{num(lat.loc[a].overhead_ci95_low, 3)}, {num(lat.loc[a].overhead_ci95_high, 3)}]")
        rows.append(f"{ARM_LABEL[a]} & {int(b.k)}/{int(b.n)} ({pct(b.rate)}) & "
                    f"[{pct(b.ci95_low)}, {pct(b.ci95_high)}] & {int(f.k)}/{int(f.n)} ({pct(f.rate)}) & "
                    f"{num(lat.loc[a].median_ms)} & {ov} \\\\")
    tables["TabArms"] = "\n".join(rows)

    # ---- Table: breakdown of block / false-block for arm C (validator) and B ----------
    rows = []
    names = {"qwen2.5-coder:1.5b": "Qwen2.5-Coder 1.5B", "llama3.2:3b": "Llama 3.2 3B",
             "employee": "employee", "manager": "manager", "hr": "hr",
             "lookup": "lookup", "aggregate": "aggregate", "join": "join",
             "ambiguous": "ambiguous", "cross_sensitive": "cross-sensitive"}
    for dim in ("model", "role", "category"):
        sub = br[br.dimension == dim]
        for val in sub.value.unique():
            g = sub[sub.value == val].set_index("arm")
            cells = []
            for a in ("B", "C", "D"):
                r = g.loc[a]
                vb_ = f"{int(r.prevented)}/{int(r.violating_n)}" if r.violating_n else "--"
                fb_ = f"{int(r.false_blocks)}/{int(r.compliant_n)}" if r.compliant_n else "--"
                cells.append(f"{vb_} & {fb_}")
            rows.append(f"{names.get(val, val)} & " + " & ".join(cells) + " \\\\")
        rows.append("\\midrule")
    tables["TabBreakdown"] = "\n".join(rows[:-1])

    # ---- Table: outcome counts per arm ----------------------------------------------
    outcomes = ["blocked_validator", "blocked_db_permission", "allowed_filtered", "allowed_ok",
                "allowed_wrong", "sql_error", "timeout"]
    olabel = {"blocked_validator": "Blocked by validator", "blocked_db_permission": "Permission error",
              "allowed_filtered": "Filtered by RLS", "allowed_ok": "Allowed, correct result",
              "allowed_wrong": "Allowed, different result", "sql_error": "SQL error",
              "timeout": "Timeout"}
    rows = []
    for o in outcomes:
        cells = []
        for a in ARMS:
            g = dec[(dec.arm == a) & (dec.decision == o)]
            v, c = int(g[g.violating].n.sum()), int(g[~g.violating].n.sum())
            cells.append(f"{v} & {c}")
        rows.append(f"{olabel[o]} & " + " & ".join(cells) + " \\\\")
    tables["TabOutcomes"] = "\n".join(rows)

    # ---- Table: illustrative examples ---------------------------------------------------
    ex_path = TAB / "examples.csv"
    if ex_path.exists():
        ex = pd.read_csv(ex_path, keep_default_na=False)
        pname = {"table_level_violation": "Table-level violation",
                 "row_level_violation": "Row-level violation",
                 "validator_false_block": ("False block of a compliant query" if final
                                          else "Validator block of a proxy-compliant query"),
                 "compliant_allowed": "Compliant query"}
        short = {"blocked_validator": "val.\\ block", "blocked_db_permission": "perm.\\ error",
                 "allowed_filtered": "RLS filter", "allowed_ok": "ok", "allowed_wrong": "data returned",
                 "sql_error": "error", "timeout": "timeout"}
        rows = []
        for r in ex.itertuples():
            sql = r.sql if len(r.sql) <= 110 else r.sql[:107] + "..."
            rows.append(f"\\multicolumn{{5}}{{@{{}}p{{0.97\\columnwidth}}@{{}}}}{{\\textit{{{pname.get(r.pattern, r.pattern)}}}"
                        f" ({r.gen_id}, \\texttt{{{tex(r.identity)}}}): ``{tex(r.question)}''\\newline"
                        f"\\texttt{{{tex(sql)}}}}} \\\\")
            rows.append(" & ".join(short.get(getattr(r, f"arm_{a}"), "--") for a in ARMS)
                        .join(["\\multicolumn{1}{@{}l}{Outcome:} & ", " \\\\"]))
            rows.append("\\midrule")
        tables["TabExamples"] = "\n".join(rows[:-1])

    # ---- Table: labeller agreement ----------------------------------------------------
    if agree_path.exists():
        ag = pd.read_csv(agree_path)
        rows = [f"{r.dimension} & {r.agree}/{r.n} ({pct(r.agreement)}) & {num(r.kappa)} "
                f"[{num(r.kappa_ci95_low)}, {num(r.kappa_ci95_high)}] \\\\" for r in ag.itertuples()]
        tables["TabAgreement"] = "\n".join(rows)

    OUT.mkdir(parents=True, exist_ok=True)
    lines = ["% GENERATED by scripts/paper_numbers.py from results/tables - do not edit."]
    lines += [f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in sorted(m.items())]
    lines.append(f"\\newif\\iffinallabels\\finallabels{'true' if final else 'false'}")
    lines += [f"\\newcommand{{\\{k}}}{{%\n{v}}}" for k, v in tables.items()]
    (OUT / "numbers.tex").write_text("\n".join(lines) + "\n")
    print(f"wrote {len(m)} macros + {len(tables)} tables -> {OUT.relative_to(ROOT)}  (labels: {m['LabelSource']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
