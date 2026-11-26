"""Analytics layer (A14). Descriptive, no target.

Runs over a set of notices: the eForms seed set until the classifier exists, then the
classifier-positive set. Groups by buyer country and quarter; by capability once tags exist
(data/tags.parquet with columns publication_number, capability).
Supplier key: cluster id from data/suppliers.parquet when present, else the lower-cased name.
"""

import argparse

import duckdb
import polars as pl

from src.config import DATA, ROOT, load

FULL = str(DATA / "ted/full/day/*.parquet")


def con() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect()
    c.execute(f"create view notices as select * from read_parquet('{FULL}')")
    return c


def scope_view(c: duckdb.DuckDBPyConnection, ids_path: str | None) -> None:
    """`scope` = the notices analysed. Default: eForms seed (any seed route)."""
    if ids_path:
        c.execute(
            f"create view scope as select n.* from notices n "
            f"join read_parquet('{ids_path}') i using (publication_number)"
        )
    else:
        c.execute(
            "create view scope as select * from notices where schema_era = 'eforms' and "
            "list_has_any(routes, ['cpv35','cpv506','cpv734','cpv7522','directive'])"
        )


def tables(c: duckdb.DuckDBPyConnection, group: str) -> dict[str, duckdb.DuckDBPyRelation]:
    """`group` is a SQL expression over scope columns, e.g. buyer country or quarter."""
    sup = DATA / "suppliers.parquet"
    supplier = (
        f"coalesce((select any_value(cluster) from read_parquet('{sup}') s "
        "where s.name = w.name and s.country = w.country), lower(trim(w.name)))"
        if sup.exists()
        else "lower(trim(w.name))"
    )
    c.execute(
        f"""
        create or replace temp table g as
        select *, {group} as grp from scope
        """
    )
    out = {}
    cap = load()["analytics"]["value_cap_eur"]
    c.execute(f"set variable cap = {cap}")
    out["value"] = c.sql(
        """
        select grp,
          count(*) filter (where form_type = 'result') as results,
          count(*) filter (where form_type = 'result' and total_value is not null
                           and total_value_cur = ['EUR']) as results_eur,
          count(*) filter (where form_type = 'result' and total_value_cur = ['EUR']
                           and total_value > getvariable('cap')) as over_cap,
          round(sum(total_value) filter (where form_type = 'result'
                and total_value_cur = ['EUR'] and total_value <= getvariable('cap')) / 1e6, 1)
            as awarded_eur_m,
          round(1 - results_eur / nullif(results, 0), 3) as share_left_out
        from g group by grp order by awarded_eur_m desc nulls last
        """
    )
    out["single_bid"] = c.sql(
        """
        with lots as (
          select grp, try_cast(unnest(submission_counts) as int) as n,
                 unnest(submission_codes) as code
          from g where form_type = 'result')
        select grp, count(*) as lot_results,
               round(avg((n = 1)::int), 3) as single_bid_rate
        from lots where code = 'tenders' and n is not null
        group by grp order by lot_results desc
        """
    )
    out["days_to_award"] = c.sql(
        """
        with p as (
          select procedure_id, any_value(grp) as grp,
            min(publication_date) filter (where form_type = 'competition') as opened,
            min(try_cast(left(d, 10) as date)) filter (where form_type = 'result') as awarded
          from (select *, unnest(coalesce(nullif(winner_decision_dates, []), [null])) as d from g)
          where procedure_id is not null group by procedure_id)
        select grp, count(*) as procedures,
               median(date_diff('day', opened, awarded)) as median_days
        from p where opened is not null and awarded >= opened
        group by grp order by procedures desc
        """
    )
    out["cross_border"] = c.sql(
        """
        with w as (
          select grp, unnest(winner_countries) as wc, buyer_countries
          from g where form_type = 'result' and len(buyer_countries) > 0)
        select grp, count(*) as awards,
               round(avg((not list_contains(buyer_countries, wc))::int), 3) as cross_border
        from w group by grp order by awards desc
        """
    )
    out["hhi"] = c.sql(
        f"""
        with w as (
          select grp, unnest(winner_names) as name, winner_countries[1] as country, total_value
          from g where form_type = 'result' and total_value_cur = ['EUR']
            and total_value <= getvariable('cap') and len(winner_names) = 1),
        s as (select grp, {supplier} as supplier, sum(total_value) as v from w group by all),
        t as (select grp, supplier, v / sum(v) over (partition by grp) as share from s)
        select grp, count(*) as suppliers, round(sum(share * share) * 10000) as hhi
        from t group by grp order by suppliers desc
        """
    )
    return out


GROUPS = {
    "country": "buyer_countries[1]",
    "quarter": "strftime(publication_date, '%Y') || '-Q' || quarter(publication_date)",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", help="parquet with publication_number; default eForms seed")
    a = ap.parse_args()
    c = con()
    scope_view(c, a.ids)
    tags = DATA / "tags.parquet"
    groups = dict(GROUPS)
    if tags.exists():
        c.execute(
            f"create or replace view scope as select s.*, t.capability from scope s "
            f"join read_parquet('{tags}') t using (publication_number)"
        )
        groups["capability"] = "capability"
    out_dir = DATA / "analytics"
    out_dir.mkdir(exist_ok=True)
    lines = [
        "# Analytics (A14)",
        "",
        f"Scope: {'ids from ' + a.ids if a.ids else 'eForms seed notices (no classifier yet)'}. "
        "Descriptive only. Generated by `make analytics`.",
    ]
    for gname, expr in groups.items():
        for tname, rel in tables(c, expr).items():
            df = pl.DataFrame(rel.fetchall(), schema=rel.columns, orient="row")
            df.write_parquet(out_dir / f"{tname}_by_{gname}.parquet")
            lines += ["", f"## {tname.replace('_', ' ')} by {gname}", "", md(df.head(15))]
    (ROOT / "docs/analytics.md").write_text("\n".join(lines) + "\n")
    print("wrote docs/analytics.md")


def md(df) -> str:
    head = "| " + " | ".join(df.columns) + " |"
    sep = "|" + "---|" * len(df.columns)
    rows = ["| " + " | ".join("" if v is None else str(v) for v in r) + " |" for r in df.rows()]
    return "\n".join([head, sep, *rows])


if __name__ == "__main__":
    main()
