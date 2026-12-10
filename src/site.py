"""Static site (week 6). Publishes derived records only: ids, dates, countries, language,
TED's own title field, an English translation of the buyer's title (src/titles.py),
classifier score, why each notice is included, award values, and the
TED link. No supplier names, no notice body text.

Scope: the classifier-positive set: data/positives.parquet (frozen estimate population, written
by classify share) and data/positives_new.parquet (later notices, written by src.refresh).
"""

import json
import shutil

import duckdb

from src.config import DATA, ROOT, load

SITE = ROOT / "site"


def records() -> tuple[list[dict], str]:
    """One record per flagged notice: id, date, country, language, form, TED title, outside 35,
    classifier score (s), why it is in the set (w), defence core (k), award value (v).

    w letters: b = defence or security buyer (declared main activity, or reviewed by hand),
    d = defence directive, c = a defence CPV code (config defence_codes), m = model only.
    v: EUR total on award notices only, once per procedure, under the A17 cap.
    """
    import polars as pl

    from src import buyers

    cfg = load()
    full = f"{DATA}/ted/full/day/*.parquet"
    pos = [str(f) for f in sorted(DATA.glob("positives*.parquet"))]  # frozen + post-freeze
    cap = float(cfg["analytics"]["value_cap_eur"])
    df = duckdb.sql(
        f"""select n.publication_number as id, n.publication_date::varchar as d,
                   n.buyer_countries[1] as c, n.language as l, n.form_type as f,
                   n.title_en as t, n.title as ot, n.outside_35 as o, p.score, n.cpv,
                   n.legal_basis,
                   n.main_activities, n.buyer_names, n.buyer_countries,
                   coalesce(n.procedure_id, n.publication_number) as proc,
                   if(n.form_type = 'result' and n.total_value_cur = ['EUR']
                      and n.total_value <= {cap}, round(n.total_value), null) as v
            from read_parquet('{full}') n
            join read_parquet({pos}) p using (publication_number)
            where n.schema_era = 'eforms'
            order by n.publication_date desc, n.publication_number"""
    ).pl()
    from src.titles import cached

    english = cached()  # buyer's own title -> English (src/titles.py), a reading aid
    kept = buyers.reviewed()
    codes = "^(" + "|".join(cfg["defence_codes"]) + ")"
    reviewed = [
        any((buyers.norm(b), c) in kept for b in bs or [] for c in cs or [])
        for bs, cs in df.select("buyer_names", "buyer_countries").iter_rows()
    ]
    act = df["main_activities"].list.eval(pl.element().is_in(["defence", "pub-os"])).list.any()
    df = df.with_columns(
        buyer=pl.Series(reviewed) | act.fill_null(False),
        directive=pl.col("legal_basis").list.contains("32009L0081").fill_null(False),
        code=pl.col("cpv").list.eval(pl.element().str.contains(codes)).list.any().fill_null(False),
    )
    # award value once per procedure: the oldest award notice in the file carries it
    first = df.filter(pl.col("v").is_not_null()).group_by("proc").agg(pl.col("id").last())
    df = df.with_columns(
        v=pl.when(pl.col("id").is_in(first["id"].implode())).then("v").otherwise(None)
    )
    out = []
    for r in df.iter_rows(named=True):
        w = (
            ("b" if r["buyer"] else "")
            + ("d" if r["directive"] else "")
            + ("c" if r["code"] else "")
        )
        rec = {
            "id": r["id"],
            "d": r["d"],
            "c": r["c"],
            "f": r["f"],
            "t": r["t"],
            "o": int(bool(r["o"])),
            "s": round(r["score"], 2),
            "w": w or "m",
            "k": int(bool(r["buyer"] or r["directive"])),
        }
        if r["v"] is not None:
            rec["v"] = r["v"]
        en = english.get(r["ot"]) if r["l"] != "eng" else None
        if en and r["t"] and r["ot"] and r["t"].endswith(r["ot"]):
            # TED's title is "Country – CPV label – buyer's title": only the translated
            # buyer's title is stored; the page puts TED's English prefix back in front
            rec["e"] = en
        out.append(rec)
    return out, "notices the classifier flags as defence-relevant"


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
    (SITE / "synonyms.json").write_text(
        json.dumps(load()["explorer_synonyms"], ensure_ascii=False, separators=(",", ":"))
    )
    html = (ROOT / "src/site.html").read_text().replace("__SCOPE__", label)
    (SITE / "explore.html").write_text(html)
    print(f"site/explore.html with {len(rows)} records ({label})")
    from src import landing

    landing.main()


if __name__ == "__main__":
    main()
