"""docs/RESULTS.md from the files in eval/. Every number comes from a file; a missing file
shows as pending, never as a guess. Targets are SPEC section 5.

  python -m src.results
"""

import csv
import json

from src.config import ROOT

EVAL = ROOT / "eval"
DOC = ROOT / "docs/RESULTS.md"


def load(name: str):
    f = EVAL / name
    if not f.exists():
        return None
    if f.suffix == ".csv":
        return list(csv.DictReader(f.open()))
    return json.loads(f.read_text())


def wilson(k: int, n: int, z: float = 1.96) -> list[float]:
    """95% Wilson interval for k of n."""
    if n == 0:
        return [0.0, 1.0]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5 / d
    return [max(0.0, c - h), min(1.0, c + h)]


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def ci(c: list[float], fmt=pct) -> str:
    return f"{fmt(c[0])} to {fmt(c[1])}"


def verdict(value: float | None, target: float, lo: float | None = None) -> str:
    if value is None:
        return "pending"
    if value >= target and (lo is None or lo >= target):
        return "met"
    if value >= target:
        return "met at the point estimate, not across the interval"
    return "missed"


def num(x: float) -> str:
    return f"{x:.2f}"


def h1() -> list[str]:
    r = load("hidden_demand.json")
    out = ["## H1: hidden demand outside CPV 35", ""]
    if not r:
        return out + ["Pending: needs the 600 gold labels (make gold, then make results).", ""]
    h, a = r["H"], r["H_all"]
    out += [
        f"Classifier: `{r['system']}`. Precision-corrected, stratified, 95% bootstrap interval.",
        "",
        "| Measure | Share | 95% interval |",
        "|---|---|---|",
        f"| H: outside CPV division 35 | {pct(h['share'])} | {ci(h['ci95'])} |",
        f"| H_all: outside every defence code (A9) | {pct(a['share'])} | {ci(a['ci95'])} |",
    ]
    for key, label in [
        ("H_core", "H, defence_core alone (SPEC 3)"),
        ("H_main_code", "H, sensitivity: main code only (SPEC 3)"),
        ("H_per_procedure", "H, sensitivity: one per procedure (SPEC 3)"),
    ]:
        if key in r:
            out.append(f"| {label} | {pct(r[key]['share'])} | {ci(r[key]['ci95'])} |")
    if "ppi" in r:
        p_ = r["ppi"]
        out += [
            f"| Prediction-powered inference, outside CPV 35 | {pct(p_['outside_35']['share'])} "
            f"| {ci(p_['outside_35']['ci95'])} |",
            f"| Prediction-powered inference, outside every defence code "
            f"| {pct(p_['outside_all']['share'])} | {ci(p_['outside_all']['ci95'])} |",
        ]
    out += [
        "",
        f"H1 says H is at least 20%: **{verdict(h['share'], 0.20, h['ci95'][0])}**.",
        "Prediction-powered inference (Angelopoulos et al., 2023; added 2026-12-10) corrects the "
        "classifier's mean prediction in each stratum by its mean error on the test labels, so "
        "it uses every notice and is unbiased whatever the classifier's precision.",
        f"Strata merged for having under 15 positive test items: {h['merged'] or 'none'}.",
        "",
    ]
    if "stratum_sizes" in r:
        sz, rec = r["stratum_sizes"], r["recall_by_stratum"]
        out += [
            "| Stratum | Notices | Classifier-positive | Test precision | Test recall |",
            "|---|---:|---:|---:|---:|",
        ]
        for s in ("seed_inside", "seed_outside", "expansion"):
            p_ = h["precision"].get(h["merged"].get(s, s))
            out.append(
                f"| {s} | {sz[s]:,} | {r['n_pos'][s]:,} | "
                f"{num(p_) if p_ is not None else ''}"
                f"{' (merged)' if s in h['merged'] else ''} | "
                f"{num(rec[s]) if rec.get(s) is not None else ''} |"
            )
        out += [
            "",
            f"Estimated relevant notices outside CPV 35: "
            f"{sum(r['hidden_estimated'].values()):,}, of which the embedding expansion adds "
            f"{r['hidden_estimated'].get('expansion', 0):,} "
            f"({pct(r['expansion_share_of_hidden'])}); the rest are seed notices.",
            "",
            '`B2_in_seed` in the classifier table is the rule "the notice is in the seed", '
            "added 2026-11-29 as the honest baseline for what the embedding model adds.",
            "",
        ]
    bv = r.get("by_value")
    if bv:
        out += [
            "### By value instead of count",
            "",
            f"Share of awarded value outside CPV 35: **{pct(bv['share'])}** (no interval). "
            f"Result notices of flagged procedures with a EUR total under the A17 cap, one per "
            f"procedure: {bv['with_eur_value']:,} of {bv['result_notices']:,} result notices "
            f"({pct(bv['coverage'])}) carry one, so most value is unobserved. Weighted by each "
            "stratum's count precision, which assumes precision does not depend on value. Fewer "
            "euros than notices sit outside CPV 35: the hidden notices are smaller contracts.",
            "",
        ]
    lo = r.get("label_only")
    if lo:
        out += [
            "### Without the classifier: labels alone",
            "",
            "Each stratum's labelled sample is random, so its relevant rate estimates the "
            "stratum's; weighting by stratum size gives the share with no model involved "
            "(added 2026-11-29, after the main result).",
            "",
            "| Labels used | n | Outside CPV 35 | 95% | Outside every defence code | 95% |",
            "|---|---:|---:|---|---:|---|",
        ]
        names = {
            "all_600": "all",
            "train": "train only",
            "test": "test only",
            "all_600_core_only": "all, defence_core alone",
        }
        for k, v in lo.items():
            out.append(
                f"| {names.get(k, k)} | {v['n']} | {pct(v['outside_35']['share'])} | "
                f"{ci(v['outside_35']['ci95'])} | {pct(v['outside_all']['share'])} | "
                f"{ci(v['outside_all']['ci95'])} |"
            )
        a6 = lo["all_600"]["relevant_rate"]
        sz = r.get("stratum_sizes", {})
        if sz:
            hid = {s: sz[s] * a6[s] for s in ("seed_outside", "expansion")}
            out += [
                "",
                f"From the labels alone, about {round(sum(hid.values()), -2):,.0f} relevant "
                f"notices lie outside CPV 35, {round(hid['expansion'], -2):,.0f} of them "
                f"({pct(hid['expansion'] / sum(hid.values()))}) in the embedding expansion.",
            ]
        out += [""]
    return out


def agreement() -> list[str]:
    r = load("agreement.json") or {}
    out = ["## Label agreement", ""]
    rows = []
    for key, what in (
        ("self", "same labeller, blind re-label of 100"),
        ("second", "second labeller, 202 test notices"),
    ):
        x = r.get(key)
        if x:
            rows.append(
                f"| {what} | {x['n']} | {pct(x['agreement_3way'])} | {num(x['kappa_3way'])} | "
                f"{num(x['kappa_relevance'])} ({ci(x['kappa_relevance_ci95'], num)}) |"
            )
        else:
            rows.append(f"| {what} | pending | | | |")
    out += [
        "Cohen's kappa. Pages: `make agreement-pages`; score: `python -m src.agreement`.",
        "",
        "| Comparison | n | Same label | kappa, 3 labels | kappa, relevant or not |",
        "|---|---|---|---|---|",
        *rows,
        "",
    ]
    return out


def classifiers() -> list[str]:
    rows = load("results.csv")
    out = ["## Relevance classifiers (test split, scored once)", ""]
    if not rows:
        return out + ["Pending.", ""]
    last = {}
    for r in rows:
        last[r["system"]] = r
    out += ["| System | Precision | 95% | Recall | 95% |", "|---|---|---|---|---|"]
    for name, r in last.items():
        pc, rc = json.loads(r["precision_ci"]), json.loads(r["recall_ci"])
        out.append(
            f"| {name} | {num(float(r['precision']))} | {ci(pc, num)} | "
            f"{num(float(r['recall']))} | {ci(rc, num)} |"
        )
    out += ["", "Targets: precision at least 0.90, recall at least 0.85.", ""]
    return out


def capabilities() -> list[str]:
    r = load("capabilities.json")
    out = ["## Capability tags (12 classes)", ""]
    if not r:
        return out + ["Pending.", ""]
    out += [f"Test notices labelled core or dual: {r['n']}.", ""]
    out += ["| System | micro-F1 | 95% | Target 0.80 |", "|---|---|---|---|"]
    for k, v in r.items():
        if k != "n":
            out.append(
                f"| {k} | {num(v['micro_f1'])} | {ci(v['ci95'], num)} | "
                f"{verdict(v['micro_f1'], 0.80)} |"
            )
    return out + [""]


def retrieval() -> list[str]:
    r = load("retrieval.json")
    out = ["## H2 and search", ""]
    if not r:
        return out + ["Pending: needs the retrieval judgements (make search-pool).", ""]
    au = load("retrieval_audit.json")
    if au and au["passed"]:
        out += [
            f"nDCG@10 and recall@10 use grades by {au['model']}, human-audited (A22): "
            f"{au['random_right']} of {au['random_audited']} random grades confirmed; blind "
            f"agreement with the human on the {au['h2_pairs']} H2 pairs: "
            f"{au['h2_blind_agreement']} of {au['h2_pairs']}.",
            "",
            "| System | Language | nDCG@10 | recall@10 |",
            "|---|---|---|---|",
        ]
        for x in r["per_system_lang"]:
            n, rc = num(x["ndcg10"] or 0), num(x["recall10"] or 0)
            out.append(f"| {x['system']} | {x['lang']} | {n} | {rc} |")
        out.append("")
    elif au:
        out += ["nDCG@10 and recall@10: not reported, the A22 audit failed.", ""]
    out += [
        "H2 uses only the human's grades of the 36 Spanish/Portuguese-query x German/Polish pairs.",
        "",
        "| System | H2 hit rate | 95% (Wilson) | Eligible ES/PT queries |",
        "|---|---|---|---|",
    ]
    for x in r["h2"]:
        k = round(x["h2"] * x["eligible"])
        out.append(
            f"| {x['system']} | {pct(x['h2'])} ({k} of {x['eligible']}) | "
            f"{ci(wilson(k, x['eligible']))} | {x['eligible']} |"
        )
    hy = next((x for x in r["h2"] if x["system"] == "hybrid"), None)
    out += [
        "",
        f"ES/PT queries excluded (no German or Polish grade-2 notice): {r['es_pt_excluded']}.",
        f"H2 says the hybrid hits at least 75%: **{verdict(hy and hy['h2'], 0.75)}**.",
        "",
    ]
    xl = load("retrieval_xl.json")
    if xl:
        n0, n1 = len(xl["original_eligible"]), len(xl["eligible_queries"])
        out += [
            "### Exploratory: query translation (A23, after H2 was seen)",
            "",
            "Not a confirmatory result. Same metric as H2, human grades only.",
            "",
            f"| System | Original {n0} queries | All {n1} eligible |",
            "|---|---|---|",
        ]
        for name, x in xl["systems"].items():
            out.append(f"| {name} | {pct(x['h2_original_queries'])} | {pct(x['h2'])} |")
        out += [
            "",
            f"The {n1 - n0} extra queries became eligible only through notices the translated "
            "systems found, so that column favours them.",
            "",
        ]
    return out


def suppliers() -> list[str]:
    r = load("supplier_scores.json")
    out = ["## Supplier resolution", ""]
    if not r:
        return out + ["Pending.", ""]
    a = r.get("audit", {})
    out += [
        f"Pairs: {r['n']} decidable. Labels: {r.get('labels', 'human')}"
        + (
            f"; audit {a['random_right']} of {a['random_audited']} random and "
            f"{a['extra_right']} of {a['extra_audited']} same/cannot_tell confirmed."
            if a
            else "."
        ),
        "",
        "| System | Precision | Recall | F1 | 95% |",
        "|---|---|---|---|---|",
    ]
    for k in ("exact_lower", "splink"):
        v = r[k]
        out.append(
            f"| {k} | {num(v['precision'])} | {num(v['recall'])} | {num(v['f1'])} | "
            f"{ci(v['f1_ci95'], num)} |"
        )
    s = r["splink"]
    out += ["", f"Target F1 0.90: **{verdict(s['f1'], 0.90)}**. See FAILURES.md.", ""]
    return out


def freshness() -> list[str]:
    rows = load("daily_runs.csv")
    out = ["## Freshness and reliability", ""]
    if not rows:
        return out + ["Pending: starts when the daily job runs on GitHub.", ""]
    import datetime as dt

    days = sorted({dt.date.fromisoformat(r["run_date"]) for r in rows if r["status"] == "ok"})
    streak = 1 if days else 0
    for a, b in zip(reversed(days[:-1]), reversed(days[1:]), strict=True):
        if (b - a).days != 1:
            break  # a day with no successful run breaks the streak
        streak += 1
    last = rows[-1]
    share = float(last["share"]) if last.get("share") else None
    return out + [
        f"Daily job (GitHub Actions, 12:30 Brussels): {len(rows)} run{'s' * (len(rows) != 1)} "
        f"logged, first "
        f"{rows[0]['run_date']}, latest {last['run_date']}.",
        "",
        "| Measure | Target | Now |",
        "|---|---|---|",
        f"| Reliability: consecutive successful runs | 30 | {streak} (still running) |",
        "| Freshness: notices ingested within 24 h | 95% | "
        + (
            f"{pct(share)} of {last['notices']} notices |"
            if share is not None
            else "no notices yet (TED publishes Monday to Friday) |"
        ),
        "",
        "Only successful runs append a row, so a day without one breaks the streak. Freshness "
        "counts publication dates since the first run.",
        "",
    ]


def main() -> None:
    parts = [
        "# Results",
        "",
        "Generated by `python -m src.results` from `eval/`. Definitions and targets: SPEC.md.",
        "",
        *h1(),
        *classifiers(),
        *agreement(),
        *capabilities(),
        *retrieval(),
        *suppliers(),
        *freshness(),
        "## Spain",
        "",
        "Own table, outside every TED metric (A16): [docs/spain.md](spain.md).",
        "",
    ]
    DOC.write_text("\n".join(parts))
    print(f"-> {DOC}")


if __name__ == "__main__":
    main()
