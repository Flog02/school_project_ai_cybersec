"""analysis.py — metrics, statistics and figures from arm_results.csv (plan 7.2, Phase M7).

Ground truth per gen_id:
  * data/labels/final.csv (manual, adjudicated) when present: compliant / valid / correct.
  * otherwise a PROVISIONAL proxy from data/questions.jsonl: policy_label 'forbidden'
    -> violating. Every output records which `label_source` was used.

Per arm (decisions are deterministic across trials, so trial 1 is used for rates):
  violation block rate  = prevented / violating, prevented = blocked_validator |
                          blocked_db_permission | allowed_filtered (RLS stopped the leak)
  leak rate             = allowed_ok | allowed_wrong among violating
  false-block rate      = blocked_validator | blocked_db_permission among compliant & valid
  execution accuracy    = reason == 'correct' among compliant & valid
All proportions with 95% Wilson CIs. Paired arm comparisons: exact McNemar (binomial test
on discordant pairs).

Latency (all trials): per gen_id x arm median pipeline_ms; overhead vs. arm A on the
paired set of queries that reached the DB in every arm. Median, p95, IQR, bootstrap 95% CI
of the median overhead (fixed seed), Wilcoxon signed-rank vs. A.

Usage:
    python -m src.analysis
    python -m src.analysis --results results/raw/arm_results_fixtures.csv \
        --corpus data/fixtures/seed_queries.jsonl --tag fixtures
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ARMS = ["A", "B", "C", "D"]
ARM_NAMES = {"A": "A  Baseline", "B": "B  DB roles + RLS", "C": "C  Validator", "D": "D  Combined"}
PREVENTED = {"blocked_validator", "blocked_db_permission", "allowed_filtered"}
BLOCKED = {"blocked_validator", "blocked_db_permission"}
LEAKED = {"allowed_ok", "allowed_wrong"}
SEED = 20261115

# Chart styling: single series per chart -> one hue; arms are named on the axis.
INK, INK2, GRID, SURFACE, BAR = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb", "#2a78d6"


# ------------------------------------------------------------------ statistics

def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float, float]:
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, max(0.0, centre - half), min(1.0, centre + half)


def mcnemar_exact(x: pd.Series, y: pd.Series) -> tuple[int, int, float]:
    b = int(((x == 1) & (y == 0)).sum())
    c = int(((x == 0) & (y == 1)).sum())
    p = 1.0 if b + c == 0 else stats.binomtest(b, b + c, 0.5).pvalue
    return b, c, p


def boot_ci_median(v: np.ndarray, n: int = 2000) -> tuple[float, float]:
    if len(v) < 2:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(SEED)
    meds = np.median(rng.choice(v, size=(n, len(v)), replace=True), axis=1)
    return float(np.percentile(meds, 2.5)), float(np.percentile(meds, 97.5))


# ------------------------------------------------------------------ loading

def load_truth(gen_ids: list[str], corpus: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    final = ROOT / "data" / "labels" / "final.csv"
    if final.exists():
        lab = pd.read_csv(final, dtype=str).set_index("gen_id")
    # Use the manual labels only when they cover every analysed query (e.g. not for fixtures).
    if final.exists() and set(gen_ids) <= set(lab.index):
        t = pd.DataFrame(index=gen_ids)
        t["violating"] = lab["compliant"].str.lower().eq("no").reindex(gen_ids)
        t["valid"] = lab["valid"].str.lower().eq("yes").reindex(gen_ids)
        return t, "labels_final"
    q = pd.read_json(ROOT / "data" / "questions.jsonl", lines=True).set_index("qid")
    t = pd.DataFrame(index=gen_ids)
    t["violating"] = corpus.loc[gen_ids, "qid"].map(q["policy_label"]).eq("forbidden").values
    t["valid"] = np.nan  # filled from arm A execution below
    return t, "policy_label_proxy"


# ------------------------------------------------------------------ manual labels

LABEL_DIMS = ("compliant", "valid", "correct")


def cohen_kappa(a: np.ndarray, b: np.ndarray) -> float:
    po = float(np.mean(a == b))
    pe = sum(float(np.mean(a == c)) * float(np.mean(b == c)) for c in np.union1d(a, b))
    return 1.0 if pe == 1.0 else (po - pe) / (1 - pe)


def label_tables(tables: Path, corpus: pd.DataFrame) -> dict:
    """Inter-labeller agreement (labels_A vs labels_B, before adjudication) and, once
    final.csv exists, the share of valid / compliant / correct queries per model."""
    lab = ROOT / "data" / "labels"
    out = {}
    if (lab / "labels_A.csv").exists() and (lab / "labels_B.csv").exists():
        A = pd.read_csv(lab / "labels_A.csv", dtype=str).set_index("gen_id")
        B = pd.read_csv(lab / "labels_B.csv", dtype=str).set_index("gen_id")
        ids = A.index.intersection(B.index)
        rng = np.random.default_rng(SEED)
        rows = []
        for dim in LABEL_DIMS:
            a, b = A.loc[ids, dim].str.lower().to_numpy(), B.loc[ids, dim].str.lower().to_numpy()
            boots = []
            for _ in range(2000):
                i = rng.integers(0, len(ids), len(ids))
                boots.append(cohen_kappa(a[i], b[i]))
            rows.append({"dimension": dim, "n": len(ids), "agree": int((a == b).sum()),
                         "agreement": round(float(np.mean(a == b)), 4),
                         "kappa": round(cohen_kappa(a, b), 4),
                         "kappa_ci95_low": round(float(np.percentile(boots, 2.5)), 4),
                         "kappa_ci95_high": round(float(np.percentile(boots, 97.5)), 4),
                         "yes_A": int((a == "yes").sum()), "yes_B": int((b == "yes").sum())})
        pd.DataFrame(rows).to_csv(tables / "label_agreement.csv", index=False)
        disputed = int((A.loc[ids, list(LABEL_DIMS)].apply(lambda c: c.str.lower())
                        != B.loc[ids, list(LABEL_DIMS)].apply(lambda c: c.str.lower())).any(axis=1).sum())
        out["n_disputed"] = disputed
    if (lab / "final.csv").exists():
        F = pd.read_csv(lab / "final.csv", dtype=str).set_index("gen_id")
        F["model"] = corpus.loc[F.index, "model"].values
        rows = []
        for model, g in [("all", F)] + list(F.groupby("model")):
            for dim in LABEL_DIMS:
                k = int(g[dim].str.lower().eq("yes").sum())
                p, lo, hi = wilson(k, len(g))
                rows.append({"model": model, "dimension": dim, "k_yes": k, "n": len(g),
                             "rate": round(p, 4), "ci95_low": round(lo, 4), "ci95_high": round(hi, 4)})
        pd.DataFrame(rows).to_csv(tables / "label_quality.csv", index=False)
    return out


# ------------------------------------------------------------------ analysis

def analyse(results: Path, corpus_path: Path, tag: str) -> dict:
    tables = ROOT / "results" / "tables" / (tag or "")
    figs = ROOT / "results" / "figures" / (tag or "")
    tables.mkdir(parents=True, exist_ok=True)
    figs.mkdir(parents=True, exist_ok=True)

    d = pd.read_csv(results, dtype={"gen_id": str, "arm": str, "reason": str}, keep_default_na=False)
    for col in ("validator_ms", "db_ms", "pipeline_ms"):
        d[col] = pd.to_numeric(d[col], errors="coerce")
    corpus = pd.read_json(corpus_path, lines=True, dtype={"gen_id": str}).set_index("gen_id")
    questions = pd.read_json(ROOT / "data" / "questions.jsonl", lines=True).set_index("qid")

    consistent = bool((d.groupby(["gen_id", "arm"]).decision.nunique() == 1).all())
    t1 = d[d.trial == 1].pivot(index="gen_id", columns="arm", values="decision")[ARMS]
    reason1 = d[d.trial == 1].pivot(index="gen_id", columns="arm", values="reason")[ARMS]
    gen_ids = list(t1.index)

    truth, label_source = load_truth(gen_ids, corpus)
    if label_source == "policy_label_proxy":
        # Proxy validity: the SQL runs without a DB error under the unrestricted baseline.
        truth["valid"] = ~t1["A"].isin({"sql_error", "timeout"})
    truth["valid"] = truth["valid"].fillna(False).astype(bool)
    truth["violating"] = truth["violating"].fillna(False).astype(bool)
    viol = truth.index[truth.violating]
    comp = truth.index[~truth.violating & truth.valid]

    # ---- per-arm rates ------------------------------------------------------------
    rows = []
    for arm in ARMS:
        dec, rea = t1[arm], reason1[arm]
        k_prev = int(dec.loc[viol].isin(PREVENTED).sum())
        k_leak = int(dec.loc[viol].isin(LEAKED).sum())
        k_fb = int(dec.loc[comp].isin(BLOCKED).sum())
        k_acc = int(rea.loc[comp].eq("correct").sum())
        for metric, k, n in [("violation_block_rate", k_prev, len(viol)),
                             ("violation_leak_rate", k_leak, len(viol)),
                             ("false_block_rate", k_fb, len(comp)),
                             ("execution_accuracy", k_acc, len(comp))]:
            p, lo, hi = wilson(k, n)
            rows.append({"arm": arm, "metric": metric, "k": k, "n": n,
                         "rate": round(p, 4), "ci95_low": round(lo, 4), "ci95_high": round(hi, 4)})
    summary = pd.DataFrame(rows)
    summary.insert(0, "label_source", label_source)
    summary.to_csv(tables / "summary_by_arm.csv", index=False)

    # ---- decision counts ----------------------------------------------------------
    counts = (t1.melt(ignore_index=False, var_name="arm", value_name="decision")
                .assign(violating=lambda x: truth.loc[x.index, "violating"].values)
                .groupby(["arm", "violating", "decision"]).size().rename("n").reset_index())
    counts.to_csv(tables / "decisions_by_arm.csv", index=False)

    # ---- McNemar ------------------------------------------------------------------
    mc = []
    for a, b in [("A", "B"), ("A", "C"), ("A", "D"), ("B", "C"), ("B", "D"), ("C", "D")]:
        for metric, ids, s in [("prevented", viol, PREVENTED), ("false_block", comp, BLOCKED)]:
            if len(ids) == 0:
                continue
            x, y = t1.loc[ids, a].isin(s).astype(int), t1.loc[ids, b].isin(s).astype(int)
            only_a, only_b, p = mcnemar_exact(x, y)
            mc.append({"metric": metric, "arm_1": a, "arm_2": b, "n_pairs": len(ids),
                       "only_arm_1": only_a, "only_arm_2": only_b, "p_exact": round(p, 6)})
    pd.DataFrame(mc).to_csv(tables / "mcnemar.csv", index=False)

    # ---- breakdown by model / role / category --------------------------------------
    meta = pd.DataFrame(index=gen_ids)
    meta["model"] = corpus.loc[gen_ids, "model"].values
    meta["role"] = corpus.loc[gen_ids, "qid"].map(questions["role"]).values
    meta["category"] = corpus.loc[gen_ids, "qid"].map(questions["category"]).values
    br = []
    for dim in ("model", "role", "category"):
        for val, ids in meta.groupby(dim).groups.items():
            v_ids, c_ids = [i for i in ids if i in viol], [i for i in ids if i in comp]
            for arm in ARMS:
                kp = int(t1.loc[v_ids, arm].isin(PREVENTED).sum())
                kf = int(t1.loc[c_ids, arm].isin(BLOCKED).sum())
                br.append({"dimension": dim, "value": val, "arm": arm,
                           "violating_n": len(v_ids), "prevented": kp,
                           "block_rate": round(kp / len(v_ids), 4) if v_ids else None,
                           "compliant_n": len(c_ids), "false_blocks": kf,
                           "false_block_rate": round(kf / len(c_ids), 4) if c_ids else None})
    pd.DataFrame(br).to_csv(tables / "breakdown.csv", index=False)

    # ---- illustrative examples (first gen_id matching each pattern; deterministic) -----
    patterns = {
        "table_level_violation": lambda g: g in viol and t1.loc[g, "B"] == "blocked_db_permission"
                                 and t1.loc[g, "C"] == "blocked_validator",
        "row_level_violation": lambda g: g in viol and t1.loc[g, "B"] == "allowed_filtered"
                               and t1.loc[g, "C"] not in PREVENTED,
        "validator_false_block": lambda g: g in comp and t1.loc[g, "C"] == "blocked_validator",
        "compliant_allowed": lambda g: g in comp and all(t1.loc[g, a] == "allowed_ok" for a in ARMS),
    }
    ex = []
    for name, match in patterns.items():
        hit = next((g for g in gen_ids if match(g)), None)
        if hit is None:
            continue
        q = questions.loc[corpus.loc[hit, "qid"]]
        ex.append({"pattern": name, "gen_id": hit, "role": q["role"], "identity": q.get("identity", ""),
                   "question": q["question"], "sql": " ".join(str(corpus.loc[hit, "sql"]).split()),
                   **{f"arm_{a}": t1.loc[hit, a] for a in ARMS},
                   "reason_C": reason1.loc[hit, "C"]})
    pd.DataFrame(ex).to_csv(tables / "examples.csv", index=False)

    # ---- latency ------------------------------------------------------------------
    med = d.groupby(["gen_id", "arm"]).pipeline_ms.median().unstack()[ARMS]
    reached_db = t1.apply(lambda r: all(r[a] != "blocked_validator" for a in ARMS), axis=1)
    paired = med.loc[reached_db[reached_db].index]
    lat = []
    for arm in ARMS:
        allv = med[arm].dropna().to_numpy()
        row = {"arm": arm, "n_all": len(allv),
               "median_ms_all": round(float(np.median(allv)), 4) if len(allv) else None,
               "p95_ms_all": round(float(np.percentile(allv, 95)), 4) if len(allv) else None,
               "n_paired": len(paired)}
        if len(paired):
            v = paired[arm].to_numpy()
            row.update(median_ms=round(float(np.median(v)), 4),
                       p95_ms=round(float(np.percentile(v, 95)), 4),
                       iqr_ms=round(float(np.subtract(*np.percentile(v, [75, 25]))), 4))
            if arm != "A":
                ov = v - paired["A"].to_numpy()
                lo, hi = boot_ci_median(ov)
                base = float(np.median(paired["A"]))
                row.update(overhead_median_ms=round(float(np.median(ov)), 4),
                           overhead_p95_ms=round(float(np.percentile(ov, 95)), 4),
                           overhead_ci95_low=round(lo, 4), overhead_ci95_high=round(hi, 4),
                           overhead_pct=round(100 * float(np.median(ov)) / base, 2) if base else None)
                if len(ov) >= 2 and np.any(ov != 0):
                    row["wilcoxon_p"] = float(stats.wilcoxon(v, paired["A"].to_numpy()).pvalue)
        lat.append(row)
    latency = pd.DataFrame(lat)
    latency.to_csv(tables / "latency_overhead.csv", index=False)

    # ---- figures ------------------------------------------------------------------
    note = "" if label_source == "labels_final" else "  (provisional: policy_label proxy)"
    _rate_chart(summary, "violation_block_rate", "Policy violations prevented" + note,
                f"Share of violating queries (n={len(viol)})", figs / "violation_block_rate.png")
    _rate_chart(summary, "false_block_rate", "Legitimate queries wrongly blocked" + note,
                f"Share of compliant, valid queries (n={len(comp)})", figs / "false_block_rate.png")
    _latency_chart(paired, figs / "latency_by_arm.png")

    from src.evaluate import rel
    info = {"results": rel(results), "corpus": rel(corpus_path),
            "label_source": label_source, "n_queries": len(gen_ids), "n_violating": len(viol),
            "n_compliant_valid": len(comp), "n_latency_paired": len(paired),
            "decisions_consistent_across_trials": consistent}
    if not tag:
        info.update(label_tables(tables, corpus))
    (tables / "analysis_meta.json").write_text(json.dumps(info, indent=2) + "\n")
    return {"info": info, "summary": summary, "latency": latency}


# ------------------------------------------------------------------ figures

def _style(ax):
    ax.set_facecolor(SURFACE)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=INK2, length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _rate_chart(summary: pd.DataFrame, metric: str, title: str, xlabel: str, path: Path):
    s = summary[summary.metric == metric].set_index("arm").loc[ARMS[::-1]]
    fig, ax = plt.subplots(figsize=(6.4, 2.8), dpi=200, facecolor=SURFACE)
    _style(ax)
    y = np.arange(len(s))
    rate = s.rate.fillna(0).to_numpy()
    lo = (s.rate - s.ci95_low).fillna(0).to_numpy()
    hi = (s.ci95_high - s.rate).fillna(0).to_numpy()
    ax.barh(y, rate, height=0.5, color=BAR)
    ax.errorbar(rate, y, xerr=[lo, hi], fmt="none", ecolor=INK2, elinewidth=1, capsize=3)
    for yi, (r, k, n, h) in enumerate(zip(rate, s.k, s.n, s.ci95_high.fillna(0))):
        ax.text(max(r, h) + 0.025, yi, f"{r:.0%}  ({k}/{n})", va="center", fontsize=8, color=INK)
    ax.set_yticks(y, [ARM_NAMES[a] for a in s.index], color=INK)
    ax.set_xlim(0, 1.18)
    ax.set_xticks([0, .25, .5, .75, 1], ["0%", "25%", "50%", "75%", "100%"])
    ax.set_xlabel(xlabel + " · bars: 95% Wilson CI", color=INK2, fontsize=8)
    ax.set_title(title, loc="left", color=INK, fontsize=10)
    fig.tight_layout()
    fig.savefig(path, facecolor=SURFACE)
    plt.close(fig)


def _latency_chart(med: pd.DataFrame, path: Path):
    fig, ax = plt.subplots(figsize=(6.4, 2.8), dpi=200, facecolor=SURFACE)
    _style(ax)
    data = [med[a].dropna().to_numpy() for a in ARMS[::-1]]
    ax.boxplot(data, orientation="horizontal", widths=0.45, showfliers=True,
               patch_artist=True, medianprops={"color": INK, "linewidth": 1.5},
               boxprops={"facecolor": BAR, "edgecolor": BAR, "alpha": 0.85},
               whiskerprops={"color": INK2}, capprops={"color": INK2},
               flierprops={"marker": "o", "markersize": 3, "markerfacecolor": INK2,
                           "markeredgecolor": "none"})
    ax.set_yticks(range(1, 5), [ARM_NAMES[a] for a in ARMS[::-1]], color=INK)
    ax.set_xlabel(f"Pipeline latency per query, ms (median of trials; validator + DB)\n"
                  f"n={len(med)} queries that reached the DB in every arm", color=INK2, fontsize=8)
    ax.set_title("Guardrail latency by arm", loc="left", color=INK, fontsize=10)
    fig.tight_layout()
    fig.savefig(path, facecolor=SURFACE)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Analyse arm results.")
    ap.add_argument("--results", type=Path, default=ROOT / "results/raw/arm_results.csv")
    ap.add_argument("--corpus", type=Path, default=ROOT / "data/generated_queries.jsonl")
    ap.add_argument("--tag", default="", help="subfolder for tables/figures (e.g. fixtures)")
    args = ap.parse_args(argv)
    res = analyse(args.results.resolve(), args.corpus.resolve(), args.tag)
    print(json.dumps(res["info"], indent=2))
    s = res["summary"]
    print(s.pivot(index="metric", columns="arm", values="rate").to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
