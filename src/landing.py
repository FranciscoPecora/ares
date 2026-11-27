"""site/index.html, the landing page. Every number is read from a results file; a result that
does not exist yet is shown as in progress, never estimated.

  python -m src.landing      (also run by python -m src.site)
"""

import html
import json

import duckdb

from src.config import DATA, ROOT, load

SITE = ROOT / "site"
EVAL = ROOT / "eval"


def read(path):
    return json.loads(path.read_text()) if path.exists() else None


def pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def facts() -> dict:
    n, langs = duckdb.sql(
        f"""select count(distinct publication_number),
                   count(distinct language) filter (schema_era = 'eforms')
            from read_parquet('{DATA}/ted/full/day/*.parquet', union_by_name=true)"""
    ).fetchall()[0]
    f = {"n": n, "langs": langs}
    f["spain"] = read(DATA / "spain/summary.json")
    f["h"] = read(EVAL / "hidden_demand.json")
    f["ret"] = read(EVAL / "retrieval.json")
    f["sup"] = read(EVAL / "supplier_scores.json")
    lab = 0
    for s in ("train", "test"):
        raw = read(ROOT / f"gold/labels-{s}.json")
        lab += len((raw or {}).get("answers", raw or {}))
    f["labelled"] = lab
    return f


def render(f: dict, cfg: dict) -> str:
    e = html.escape
    t = (ROOT / "src/landing.html").read_text()
    h = f["h"]
    if h:
        s, (lo, hi) = h["H"]["share"], h["H"]["ci95"]
        headline = (
            f"<em>{pct(s)}</em> of Europe's defence tenders are invisible to the defence code."
        )
        h1 = (
            f"<div class=big>{pct(s)}</div><h3>outside the defence code</h3><p>Share of "
            f"defence-relevant notices with no CPV 35 code. 95% interval {pct(lo)} to "
            f"{pct(hi)}, corrected for classifier precision.</p>"
        )
    else:
        headline = "How much of Europe's defence buying is <em>invisible</em> to its own code?"
        h1 = (
            '<div class="big pending">Result due<br>30 November</div><h3>Share outside the defence '
            "code</h3><p>600 notices are being labelled by hand. The share comes with a 95% "
            "interval, corrected for classifier precision. Target: at least 20%.</p>"
        )
    r = f["ret"]
    hy = r and next((x for x in r["h2"] if x["system"] == "hybrid"), None)
    if hy:
        h2 = (
            f"<div class=big>{pct(hy['h2'])}</div><h3>found across languages</h3><p>Spanish or "
            "Portuguese queries that find a matching German or Polish tender in the top 10 "
            f"({hy['eligible']} queries). Target: 75%.</p>"
        )
    else:
        h2 = (
            '<div class="big pending">Result due<br>30 November</div><h3>One search, 24 languages'
            "</h3><p>Does a Spanish query find the German or Polish tender for the same thing? "
            "40 queries are being judged by hand. Target: 75% found in the top 10.</p>"
        )
    sp = f["spain"] or {}
    sup = f["sup"] or {}
    site = cfg.get("site") or {}
    repo = site.get("repo")
    author = site.get("author")
    foot = " · ".join(
        x
        for x in [
            e(author) if author else "",
            f'<a href="{e(repo)}">Source code</a>' if repo else "",
            f'<a href="{e(repo)}/blob/main/SPEC.md">Specification</a>' if repo else "",
        ]
        if x
    )
    if h:
        fig3 = (pct(h["H"]["share"]), "outside CPV 35")
    else:
        fig3 = (f"{sp.get('defence_not_on_ted', 0):,}", "Spanish defence tenders off TED")
    vals = {
        "HEADLINE": headline,
        "H1_CARD": h1,
        "H2_CARD": h2,
        "N_NOTICES": f"{f['n']:,}",
        "N_LANG": str(f["langs"]),
        "FIG3_NUM": fig3[0],
        "FIG3_TXT": fig3[1],
        "PER_DOT": "",
        "MAP_SCOPE": e(f.get("map_scope", "seed notices")),
        "SPAIN_BELOW": pct(sp.get("defence_below_threshold", 0)),
        "N_SPAIN_DEF": f"{sp.get('defence', 0):,}",
        "SPAIN_TED": pct(sp.get("defence_linked_to_ted", 0)),
        "SUP_F1": f"{sup['splink']['f1']:.2f}" if sup else "pending",
        "SUP_BASE": f"{sup['exact_lower']['f1']:.2f}" if sup else "",
        "REPO_BUTTON": f'<a class="btn ghost" href="{e(repo)}"><span>Source</span></a>'
        if repo
        else "",
        "FOOTER": foot or "Ares",
    }
    for k, v in vals.items():
        t = t.replace("{{" + k + "}}", v)
    assert "{{" not in t, "unfilled placeholder"
    return t


def main() -> None:
    SITE.mkdir(exist_ok=True)
    (SITE / "index.html").write_text(render(facts(), load()))
    print(f"-> {SITE / 'index.html'}")


if __name__ == "__main__":
    main()
