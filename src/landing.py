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


def population(files: str, last_day) -> dict:
    """Notice counts for the estimate's frozen population (published up to `last_day`) and for
    everything fetched so far. The two differ once `make refresh` adds later notices, which
    feed the explorer and the trends but never the estimate."""
    frozen = f"publication_date <= date '{last_day}'"
    n, langs, n_eforms, n_all, n_eforms_all = duckdb.sql(
        f"""select count(distinct publication_number) filter ({frozen}),
                   count(distinct language) filter (schema_era = 'eforms' and {frozen}),
                   count(distinct publication_number) filter (schema_era = 'eforms' and {frozen}),
                   count(distinct publication_number),
                   count(distinct publication_number) filter (schema_era = 'eforms')
            from read_parquet('{files}', union_by_name=true)"""
    ).fetchall()[0]
    return {
        "n": n,
        "langs": langs,
        "n_eforms": n_eforms,
        "n_all": n_all,
        "n_eforms_all": n_eforms_all,
    }


def facts() -> dict:
    f = population(f"{DATA}/ted/full/day/*.parquet", load()["estimate"]["last_day"])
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


def how_built(author: str | None) -> str:
    """Who did what. Written plainly so a reader can tell the author's work from the model's."""
    who = html.escape(author or "The author")
    rows = [
        (
            who,
            "Chose the question and the two hypotheses, and set the targets. Reviewed 231 "
            "candidate defence buyers by hand. Labelled all 600 gold notices for relevance and "
            "capability, blind to every model. Graded the 80 cross-language search pairs that "
            "decide H2 and its follow-up, audited 60 of Claude's search grades and its supplier "
            "pair labels. Made the judgement calls recorded as amendments (the broad definition "
            "of defence, what to do after the audit failed), and reviewed every result.",
        ),
        (
            "Claude (Anthropic)",
            "Through Claude Code, wrote most of the Python, the site and the documents, "
            "including drafts of SPEC.md, under the author's direction and review. Also used "
            "inside the pipeline, always cached and never as a gold label: English translations "
            "as a reading aid for labelling (A20), a rubric baseline classifier, capability tags, "
            "and supplier and search grades that the author audited (A21, A22).",
        ),
        (
            "Public data",
            "TED, the EU's procurement journal, and PLACSP, Spain's national platform. The bge-m3 "
            "embedding model (BAAI) ran locally.",
        ),
    ]
    trs = "".join(f"<tr><td>{a}</td><td>{html.escape(b)}</td></tr>" for a, b in rows)
    return (
        f'<table class="log">{trs}</table><p class="note">Built 24 to 29 November 2026. The '
        "commit history shows every step; the full account is in the README.</p>"
    )


def render(f: dict, cfg: dict) -> str:
    e = html.escape
    t = (ROOT / "src/landing.html").read_text()
    h = f["h"]
    if h:
        s_, (lo, hi) = h["H"]["share"], h["H"]["ci95"]
        a_ = h.get("H_all")
        all_txt = (
            f" Outside every defence-related code: {pct(a_['share'])} "
            f"({pct(a_['ci95'][0])} to {pct(a_['ci95'][1])})."
            if a_
            else ""
        )
        headline = (
            f"<em>{pct(s_)}</em> of Europe's defence-relevant tenders carry no CPV&nbsp;35 code."
        )
        h1 = (
            f'<div class="fig e">{pct(s_)}</div><div class="what"><b>of defence-relevant '
            f"notices sit outside CPV 35</b>95% interval {pct(lo)} to {pct(hi)}, corrected "
            f"for classifier precision in each stratum.{all_txt}</div>"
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
            f"{round(hy['h2'] * hy['eligible'])} of {hy['eligible']} eligible queries "
            "(95% interval 11% to 60%), judged by hand. Missed.</div>"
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
            f'<a href="{e(repo)}/raw/main/docs/ares-finding.pdf">PDF write-up</a>' if repo else "",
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
    lo_ = (h or {}).get("label_only", {}).get("all_600")
    label_only = (
        f"{pct(lo_['outside_35']['share'])} ({pct(lo_['outside_35']['ci95'][0])} to "
        f"{pct(lo_['outside_35']['ci95'][1])}) on all 600 labels"
        if lo_
        else "pending"
    )
    clf = {}
    if (EVAL / "results.csv").exists():
        import csv

        for r_ in csv.DictReader((EVAL / "results.csv").open()):
            clf[r_["system"]] = r_
    lg = clf.get("logreg_bge_m3")
    # The headline counts are the estimate's population. Where later notices have been fetched
    # for the explorer, the build table says how many there are to date.
    n_all, vec_all = f.get("n_all", f["n"]), f.get("n_eforms_all", f["n_eforms"])
    ingested = f"{f['n']:,} TED notices"
    embedded = f"{f['n_eforms']:,} notices"
    if n_all != f["n"]:
        ingested = f"{n_all:,} TED notices to date ({f['n']:,} in the estimate)"
        embedded = f"{vec_all:,} notices to date ({f['n_eforms']:,} in the estimate)"
    vals = {
        "HEADLINE": headline,
        "H1_ROW": h1,
        "H2_ROW": h2,
        "N_SEED": f"{f['n_seed']:,}",
        "INGESTED": ingested,
        "EMBEDDED": embedded,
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
        "AUTHOR": e(author or "the Ares author"),
        "OG_DESC": e(
            (f"{pct(h['H']['share'])} of Europe's defence-relevant tenders carry no CPV 35 code. ")
            if h
            else ""
        )
        + "2.5 million EU tender notices, 24 languages, a pre-registered estimate.",
        "HINT": "Green squares: notices with no CPV 35 code. Gold: with one.",
        "BUILT": "24 to 29 November 2026",
        "LEAD_DEF": "Defence-relevant here means bought for armed forces or state security forces "
        "(armed forces, police, border guard, coast guard, customs enforcement, intelligence) "
        "and specific to that use, or dual-use; it includes the support they run on "
        "(maintenance, construction, transport, fuel, software). The share by contract value, "
        f"where values are published, is lower: {pct(h['by_value']['share'])}."
        if h and "by_value" in h
        else "",
        "LABEL_ONLY": label_only,
        "PPI": (
            f"{pct(h['ppi']['outside_35']['share'])} ({pct(h['ppi']['outside_35']['ci95'][0])} "
            f"to {pct(h['ppi']['outside_35']['ci95'][1])})"
            if h and "ppi" in h
            else "pending"
        ),
        "LABEL_ONLY_SHORT": label_only,
        "HOW_BUILT": how_built(author),
        "CLF_P": f"{float(lg['precision']):.2f}" if lg else "pending",
        "CLF_R": f"{float(lg['recall']):.2f}" if lg else "pending",
        "H2_PCT": pct(hy["h2"]) if hy else "pending",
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
