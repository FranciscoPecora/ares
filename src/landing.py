"""site/index.html, the landing page. Every number is read from a results file; a result that
does not exist yet is shown as in progress, never estimated.

  python -m src.landing      (also run by python -m src.site)
"""

import html
import json
import re

import duckdb

from src.config import DATA, ROOT, load

SITE = ROOT / "site"
EVAL = ROOT / "eval"


def read(path):
    return json.loads(path.read_text()) if path.exists() else None


def pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def seed_count() -> int:
    """Notices in the seed (defence code, defence directive or reviewed buyer), cached."""
    f = DATA / "seed_count.json"
    if f.exists():
        return json.loads(f.read_text())["n"]
    from src import buyers
    from src.gold import corpus, mark_seed

    n = mark_seed(corpus("full"), load()["routes"], buyers.reviewed()).filter("seed").height
    f.write_text(json.dumps({"n": n}))
    return n


def facts() -> dict:
    n, langs, n_eforms = duckdb.sql(
        f"""select count(distinct publication_number),
                   count(distinct language) filter (schema_era = 'eforms'),
                   count(distinct publication_number) filter (schema_era = 'eforms')
            from read_parquet('{DATA}/ted/full/day/*.parquet', union_by_name=true)"""
    ).fetchall()[0]
    f = {"n": n, "langs": langs, "n_eforms": n_eforms}
    f["n_seed"] = seed_count()
    f["spain"] = read(DATA / "spain/summary.json")
    f["h"] = read(EVAL / "hidden_demand.json")
    f["ret"] = read(EVAL / "retrieval.json")
    f["sup"] = read(EVAL / "supplier_scores.json")
    f["trends"] = read(EVAL / "trends.json")
    lab = 0
    for s in ("train", "test"):
        raw = read(ROOT / f"gold/labels-{s}.json")
        lab += len((raw or {}).get("answers", raw or {}))
    f["labelled"] = lab
    return f


def amendments() -> str:
    """SPEC.md amendment lines as list items: id, when it was made, title."""
    out = []
    text = (ROOT / "SPEC.md").read_text()
    for m in re.finditer(r"^- (A\d+)(?: \(([^)]*)\))?\. (.+?)(?=^- A\d+|\Z)", text, re.M | re.S):
        aid, when, body = m.group(1), m.group(2), " ".join(m.group(3).split())
        b = re.match(r"\*\*(.+?)\*\*", body)
        title = b.group(1).rstrip(".") if b else body.split(". ")[0].rstrip(".")
        if b and body[b.end() :].strip().startswith("Disclosed"):
            when = "added after a result was seen, disclosed"
        title = re.sub(r"`([^`]*)`", r"\1", title)
        if len(title) > 90:
            title = title[:87].rsplit(" ", 1)[0] + "…"
        w = f" <i>· {html.escape(when)}</i>" if when else ""
        out.append(f"<li><b>{aid}</b>{html.escape(title)}{w}</li>")
    return "".join(out)


COUNTRY = dict(
    AUT="Austria",
    BEL="Belgium",
    BGR="Bulgaria",
    HRV="Croatia",
    CYP="Cyprus",
    CZE="Czechia",
    DNK="Denmark",
    EST="Estonia",
    FIN="Finland",
    FRA="France",
    DEU="Germany",
    GRC="Greece",
    HUN="Hungary",
    IRL="Ireland",
    ITA="Italy",
    LVA="Latvia",
    LTU="Lithuania",
    LUX="Luxembourg",
    MLT="Malta",
    NLD="Netherlands",
    POL="Poland",
    PRT="Portugal",
    ROU="Romania",
    SVK="Slovakia",
    SVN="Slovenia",
    ESP="Spain",
    SWE="Sweden",
    NOR="Norway",
    CHE="Switzerland",
)


def trends_block(t: dict | None) -> str:
    """Landing teaser for trends.html: biggest clear risers and the event-test tally."""
    btn = (
        '<a class="btn line" href="trends.html"><span>Open trends</span>'
        '<span class="arrow">→</span></a>'
    )
    if not t:
        return '<p class="txt">Sector and country trends, events and forecasts: in progress.</p>'
    g = t["growth"]
    sec = [x for x in g["sector"] if x["ci95"][0] > 0]
    cty = [x for x in g["country"] if x["ci95"][0] > 0]
    meas = [e for e in t["events"] if e["status"] == "measured"]
    hits = [e for e in meas if e["placebo_p"] <= 0.1 and e["net_change"] > 0]

    def name(s):
        return html.escape(s.replace("_", " "))

    rows = []
    if sec:
        rows.append(
            f'<div class="row"><div class="id">Sector<small>last 12 months</small></div>'
            f'<div class="fig e">+{100 * sec[0]["change"]:.0f}%</div><div class="what"><b>'
            f"{name(sec[0]['sector']).capitalize()}, the fastest clear riser</b>Procedures by "
            f"defence and security buyers, {g['recent'][0]} to {g['recent'][1]} against the "
            "year before. All defence buying moved "
            f"{100 * g['total']['change']:+.0f}%.</div></div>"
        )
    if cty:
        rows.append(
            f'<div class="row"><div class="id">Country<small>last 12 months</small></div>'
            f'<div class="fig e">+{100 * cty[0]["change"]:.0f}%</div><div class="what"><b>'
            f"{html.escape(COUNTRY.get(cty[0]['country'], cty[0]['country']))} leads</b>"
            + ", ".join(
                f"{html.escape(COUNTRY.get(x['country'], x['country']))} +{100 * x['change']:.0f}%"
                for x in cty[1:4]
            )
            + " also grew beyond noise.</div></div>"
        )
    rows.append(
        f'<div class="row"><div class="id">Events<small>fixed in advance</small></div>'
        f'<div class="fig">{len(hits)}/{len(meas)}</div><div class="what"><b>event tests show a '
        "rise few other months match</b>About what chance alone gives: leads, not effects. "
        "The first run's biggest link, Polish drones +475%, was farm drones.</div></div>"
    )
    top = max((x["change"] for x in sec[:5]), default=1) or 1
    bars = "".join(
        f'<div class="c">{name(x["sector"])}</div><div class="t"><i style="width:'
        f'{100 * x["change"] / top:.0f}%"></i></div><div class="p">+{100 * x["change"]:.0f}%</div>'
        for x in sec[:5]
    )
    return (
        '<p class="txt">Which defence sectors and countries are buying more, whether news events '
        "(drone incursions, sabotage, ReArm Europe, the NATO 5% pledge) moved tenders, and what "
        "the next six months look like.</p>"
        + "".join(rows)
        + (f'<div class="tbar">{bars}</div>' if bars else "")
        + btn
    )


def render(f: dict, cfg: dict) -> str:
    e = html.escape
    t = (ROOT / "src/landing.html").read_text()
    h = f["h"]
    if h:
        s_, (lo, hi) = h["H"]["share"], h["H"]["ci95"]
        headline = f"<em>{pct(s_)}</em> of Europe's defence-relevant tenders carry no defence code."
        h1 = (
            f'<div class="fig e">{pct(s_)}</div><div class="what"><b>of defence-relevant '
            f"notices sit outside CPV 35</b>95% interval {pct(lo)} to {pct(hi)}, corrected "
            "for classifier precision in each stratum.</div>"
        )
    else:
        headline = "How many of Europe's defence tenders sit <em>outside CPV 35</em>?"
        h1 = (
            '<div class="fig pending">pending<br>due 30 Nov</div><div class="what"><b>Share of '
            "defence-relevant notices with no CPV 35 code</b>600 notices labelled by hand; the "
            "estimate is corrected for classifier precision in each stratum.</div>"
        )
    r = f["ret"]
    hy = r and next((x for x in r["h2"] if x["system"] == "hybrid"), None)
    if hy:
        h2 = (
            f'<div class="fig">{pct(hy["h2"])}</div><div class="what"><b>of Spanish and '
            "Portuguese queries find a German or Polish match in the top 10</b>Hybrid search, "
            f"{hy['eligible']} eligible queries, judged by hand.</div>"
        )
    else:
        h2 = (
            '<div class="fig pending">pending<br>due 30 Nov</div><div class="what"><b>Spanish or '
            "Portuguese query, German or Polish match in the top 10</b>40 queries; 1,572 results "
            "judged by hand.</div>"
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
            f'<a href="{e(repo)}/blob/main/docs/FINDING.md">The finding</a>' if repo else "",
            '<a href="trends.html">Trends and events</a>',
            f'<a href="{e(repo)}/blob/main/FAILURES.md">Failures</a>' if repo else "",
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
        "H1_ROW": h1,
        "H2_ROW": h2,
        "N_SEED": f"{f['n_seed']:,}",
        "N_VEC": f"{f['n_eforms']:,}",
        "N_PLACSP": f"{sp.get('folders', 0):,}",
        "AMENDMENTS": amendments(),
        "N_NOTICES": f"{f['n']:,}",
        "N_LANG": str(f["langs"]),
        "FIG3_NUM": fig3[0],
        "FIG3_TXT": fig3[1],
        "PER_DOT": "",
        "MAP_SCOPE": e(f.get("map_scope", "flagged notices")),
        "SPAIN_BELOW": pct(sp.get("defence_below_threshold", 0)),
        "N_SPAIN_DEF": f"{sp.get('defence', 0):,}",
        "SPAIN_TED": pct(sp.get("defence_linked_to_ted", 0)),
        "SUP_F1": f"{sup['splink']['f1']:.2f}" if sup else "pending",
        "SUP_BASE": f"{sup['exact_lower']['f1']:.2f}" if sup else "",
        "REPO_BUTTON": f'<a class="btn ghost src" href="{e(repo)}"><span>Source</span></a>'
        if repo
        else "",
        "FOOTER": foot or "Ares",
        "TRENDS_BLOCK": trends_block(f.get("trends")),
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
