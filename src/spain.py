"""Spain's national layer (A16): PLACSP contract folders, in their own table.

  python -m src.spain     writes data/spain/*.parquet and docs/spain.md

Unit: the contract folder (one tender), at its latest entry. Defence = any buyer under the
Ministerio de Defensa in PLACSP's organisation tree; branch = the level just below the ministry.
Descriptive only: never enters H, H_all or a TED metric.
"""

import json

import duckdb

from src.config import DATA, ROOT, load

OUT = DATA / "spain"
DOC = ROOT / "docs/spain.md"


def build(con: duckdb.DuckDBPyConnection, cap: float) -> None:
    con.execute(f"""
    create or replace table folders as
    with e as (
      select *, row_number() over (partition by coalesce(folder_id, entry_id)
                                   order by updated desc) rn
      from read_parquet('{DATA}/placsp/month/*.parquet', union_by_name=true)
    )
    select coalesce(folder_id, entry_id) folder, updated, status, ted_uuid, over_threshold,
           buyer_parents, cpv, type_code, procedure_code,
           list_position(buyer_parents, 'Ministerio de Defensa') pos,
           pos > 0 is true defence,
           case when pos > 1 then buyer_parents[pos - 1] else 'Ministerio de Defensa' end branch,
           len(list_filter(cpv, lambda x: x like '35%')) > 0 cpv35,
           if(budget_ex_vat <= {cap}, budget_ex_vat, null) budget,
           budget_ex_vat > {cap} over_cap,
           substr(updated, 1, 4) || '-Q' || (((substr(updated, 6, 2)::int - 1) // 3) + 1) as qtr
    from e where rn = 1 and updated >= '2024-01-01'
    """)


def tables(con: duckdb.DuckDBPyConnection) -> dict[str, duckdb.DuckDBPyRelation]:
    agg = """count(*) folders,
             round(100 * avg(cpv35::int), 1) pct_cpv35,
             round(100 * avg((not cpv35)::int), 1) pct_outside_35,
             round(100 * avg(coalesce(not over_threshold, false)::int), 1) pct_below_eu_threshold,
             round(100 * avg((ted_uuid is not null)::int), 1) pct_linked_to_ted,
             round(sum(budget) / 1e6, 1) budget_eur_m,
             sum(over_cap::int) over_cap"""
    return {
        "by_year": con.sql(f"""select substr(qtr, 1, 4) as yr,
            if(defence, 'Ministerio de Defensa', 'all other buyers') buyers, {agg}
            from folders group by all order by 1, 2"""),
        "branches": con.sql(f"""select branch, {agg} from folders where defence
            group by all order by folders desc limit 15"""),
        "quarters": con.sql(f"""select qtr as quarter_last_update, {agg} from folders where defence
            group by all order by 1"""),
    }


def md(rel: duckdb.DuckDBPyRelation) -> str:
    rows = rel.fetchall()
    head = "| " + " | ".join(rel.columns) + " |\n|" + "---|" * len(rel.columns) + "\n"
    return head + "".join(
        "| " + " | ".join("" if v is None else str(v) for v in r) + " |\n" for r in rows
    )


def main() -> None:
    con = duckdb.connect()
    build(con, load()["analytics"]["value_cap_eur"])
    OUT.mkdir(parents=True, exist_ok=True)
    t = tables(con)
    for name, rel in t.items():
        rel.write_parquet(str(OUT / f"{name}.parquet"))
    n, d = con.sql("select count(*), sum(defence::int) from folders").fetchall()[0]
    below, ted, off = con.sql(
        """select avg(coalesce(not over_threshold, false)::int), avg((ted_uuid is not null)::int),
                  sum((ted_uuid is null)::int) from folders where defence"""
    ).fetchall()[0]
    summary = {
        "folders": n,
        "defence": d,
        "defence_below_threshold": below,
        "defence_linked_to_ted": ted,
        "defence_not_on_ted": off,
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    DOC.write_text(
        "# Spain: national procurement platform (PLACSP)\n\n"
        "Descriptive, own table (SPEC A16): never part of H, H_all or a TED metric. Unit is the "
        "contract folder at its latest entry, from PLACSP's monthly archives, January 2024 to "
        f"October 2026: {n:,} folders, {d:,} from buyers under the Ministerio de Defensa.\n\n"
        "Columns: share of folders with any CPV 35 code, with none, below the EU threshold "
        "(PLACSP's own flag), and carrying a TED notice id; budget is the tender budget "
        "excluding VAT, in EUR million, with values above EUR 5 bn left out and counted "
        "(A17). `pct_outside_35` among defence-ministry buyers is a buyer-based proxy, not H: "
        "the buyer list includes generic purchases that the TED labels would call not_defence.\n\n"
        "## By year\n\n"
        + md(t["by_year"])
        + "\n## Ministerio de Defensa by branch (top 15)\n\n"
        + md(t["branches"])
        + "\n## Ministerio de Defensa by quarter of last update\n\n"
        + md(t["quarters"])
    )
    print(f"{n:,} folders, {d:,} defence -> {DOC}")


if __name__ == "__main__":
    main()
