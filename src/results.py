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
        "",
        f"H1 says H is at least 20%: **{verdict(h['share'], 0.20, h['ci95'][0])}**.",
        f"Strata merged for having under 15 positive test items: {h['merged'] or 'none'}.",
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
        "| System | H2 hit rate | Eligible ES/PT queries |",
        "|---|---|---|",
    ]
    for x in r["h2"]:
        out.append(f"| {x['system']} | {pct(x['h2'])} | {x['eligible']} |")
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
    return out + [f"Daily runs logged: {len(rows)}. Latest: {rows[-1]}", ""]


def main() -> None:
    parts = [
        "# Results",
        "",
        "Generated by `python -m src.results` from `eval/`. Definitions and targets: SPEC.md.",
        "",
        *h1(),
        *classifiers(),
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
