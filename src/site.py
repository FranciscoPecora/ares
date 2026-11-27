"""Static site (week 6). Publishes derived records only: ids, dates, countries, language,
TED's own English title, capability tags and LLM summaries when they exist, values, and the
TED link. No original-language text, no supplier names.

Scope: the classifier-positive set when data/positives.parquet exists, else the eForms seed,
labelled as such on the page.
"""

import json
import shutil

import duckdb

from src.config import DATA, ROOT

SITE = ROOT / "site"


def records() -> tuple[list[dict], str]:
    full = f"{DATA}/ted/full/day/*.parquet"
    pos = DATA / "positives.parquet"
    if pos.exists():
        scope = f"publication_number in (select publication_number from '{pos}')"
        label = "classifier-positive notices"
    else:
        scope = "list_has_any(routes, ['cpv35','cpv506','cpv734','cpv7522','directive'])"
        label = "seed notices: a defence code, the defence directive or a defence buyer"
    tags = DATA / "tags.parquet"
    join = (
        f"left join (select publication_number, list(capability) caps, any_value(summary) summary "
        f"from '{tags}' group by 1) t using (publication_number)"
        if tags.exists()
        else ""
    )
    cols = "t.caps, t.summary" if tags.exists() else "null as caps, null as summary"
    rel = duckdb.sql(
        f"""select n.publication_number as id, n.publication_date::varchar as d,
                   n.buyer_countries[1] as c, n.language as l, n.form_type as f,
                   n.title_en as t, n.outside_35 as o,
                   if(n.total_value_cur = ['EUR'] and n.total_value <= 5e9,
                      round(n.total_value), null) as v, {cols}
            from read_parquet('{full}') n {join}
            where n.schema_era = 'eforms' and {scope}
            order by n.publication_date desc"""
    )
    return [dict(zip(rel.columns, r, strict=True)) for r in rel.fetchall()], label


def main() -> None:
    rows, label = records()
    SITE.mkdir(exist_ok=True)
    (SITE / "data.json").write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")))
    counts: dict[str, list[int]] = {}
    for r in rows:
        if r["c"]:
            x = counts.setdefault(r["c"], [0, 0])
            x[0] += 1
            x[1] += bool(r["o"])
    agg = [{"c": c, "n": n, "out": o} for c, (n, o) in sorted(counts.items())]
    (SITE / "countries.json").write_text(json.dumps(agg, separators=(",", ":")))
    shutil.copy(ROOT / "src/ares.js", SITE / "ares.js")
    html = (ROOT / "src/site.html").read_text().replace("__SCOPE__", label)
    (SITE / "explore.html").write_text(html)
    print(f"site/explore.html with {len(rows)} records ({label})")
    from src import landing

    landing.main()


if __name__ == "__main__":
    main()
