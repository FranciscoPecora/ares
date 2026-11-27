"""Supplier resolution (A13, A18).

  python -m src.suppliers cities   fetch winner-city for eForms pool award notices (TED API)
  python -m src.suppliers pairs    draw the 300 labelling pairs -> gold/supplier_pairs.csv + page
  python -m src.suppliers link     Splink, unsupervised -> data/suppliers.parquet
  python -m src.suppliers score    pairwise F1 of baseline and system on the labelled pairs

Records come from single-winner notices only: TED returns winner names, countries, ids and
cities as separate lists, so with several winners they cannot be paired reliably.
"""

import argparse
import json
import unicodedata

import duckdb
import numpy as np
import polars as pl

from src.config import DATA, ROOT, load
from src.ted import Client

POOL = str(DATA / "ted/pool/month/*.parquet")
CITY = DATA / "winner_city.parquet"
RECORDS = DATA / "supplier_records.parquet"
PAIRS = ROOT / "gold/supplier_pairs.csv"
LABELS = ROOT / "gold/supplier_labels.json"
OUT = DATA / "suppliers.parquet"

FORMS = {
    "gmbh",
    "mbh",
    "ag",
    "kg",
    "co",
    "sa",
    "sas",
    "sarl",
    "srl",
    "spa",
    "sl",
    "slu",
    "bv",
    "nv",
    "ltd",
    "limited",
    "plc",
    "llc",
    "inc",
    "oy",
    "oyj",
    "ab",
    "as",
    "asa",
    "aps",
    "kft",
    "zrt",
    "rt",
    "sro",
    "spol",
    "sp",
    "zoo",
    "z",
    "o",
    "ooo",
    "doo",
    "dd",
    "ad",
    "eood",
    "ood",
    "ae",
    "ee",
    "ike",
    "oe",
    "uab",
    "sia",
    "ou",
    "lda",
    "unipessoal",
    "se",
    "gie",
    "ug",
    "ohg",
    "ev",
    "sc",
    "sca",
    "scs",
    "srls",
    "snc",
    "bvba",
    "cvba",
    "vof",
    "ks",
    "vos",
    "akciova",
    "spolecnost",
    "spolka",
    "akcyjna",
    "ograniczona",
    "odpowiedzialnoscia",
    "the",
    "und",
    "and",
    # long forms, added before any pair was labelled
    *"""aktsiaselts osauhing sabiedriba ierobezotu atbildibu akcine bendrove uzdaroji sociedad
    limitada anonima sociedade societe anonyme responsabilite limitee gesellschaft beschrankter
    haftung aktiengesellschaft societa responsabilita limitata besloten vennootschap naamloze
    aktiebolag osakeyhtio rucenim omezenym korlatolt felelossegu tarsasag druzba omejeno
    odgovornostjo drustvo ogranicenom odgovornoscu anonymi etaireia societate raspundere
    aktieselskab anpartsselskab siedziba ul nip regon ar""".split(),
}


FOLD = str.maketrans({"ł": "l", "đ": "d", "ø": "o", "æ": "ae", "ß": "ss", "ı": "i", "œ": "oe"})


def norm(name: str | None) -> str:
    """Lower case, no accents, no punctuation; legal forms, joiners and single letters removed."""
    s = unicodedata.normalize("NFKD", (name or "").lower().translate(FOLD))
    s = "".join(c if c.isalnum() else " " for c in s if not unicodedata.combining(c))
    return " ".join(t for t in s.split() if t not in FORMS and len(t) > 1)


def cities() -> None:
    ids = [
        r[0]
        for r in duckdb.sql(
            f"select distinct publication_number from read_parquet('{POOL}') "
            "where schema_era = 'eforms' and len(winner_names) = 1 order by 1"
        ).fetchall()
    ]
    have = set(pl.read_parquet(CITY)["publication_number"]) if CITY.exists() else set()
    todo = [i for i in ids if i not in have]
    cfg = load()["ted"]
    client = Client(cfg)
    rows = pl.read_parquet(CITY).to_dicts() if CITY.exists() else []
    for k in range(0, len(todo), cfg["page_size"]):
        batch = todo[k : k + cfg["page_size"]]
        q = "publication-number IN (" + " ".join(batch) + ")"
        got = {n["publication-number"]: n for n in client.page(q, 1, ["winner-city"])["notices"]}
        for i in batch:
            v = got.get(i, {}).get("winner-city") or []
            rows.append({"publication_number": i, "winner_cities": list(dict.fromkeys(v))})
        if k // cfg["page_size"] % 20 == 0 or k + cfg["page_size"] >= len(todo):
            pl.DataFrame(
                rows, schema={"publication_number": pl.String, "winner_cities": pl.List(pl.String)}
            ).write_parquet(CITY)
            print(f"{len(rows)} / {len(ids)}", flush=True)


def records() -> pl.DataFrame:
    """One row per distinct (name, country, id, city). City only when a single one is given."""
    df = duckdb.sql(
        f"""
        select n.winner_names[1] as name,
               if(len(n.winner_countries) = 1, n.winner_countries[1], null) as country,
               if(len(n.winner_ids) = 1, n.winner_ids[1], null) as ident,
               if(len(c.winner_cities) = 1, c.winner_cities[1], null) as city,
               count(*) as notices
        from read_parquet('{POOL}') n
        left join read_parquet('{CITY}') c using (publication_number)
        where n.schema_era = 'eforms' and len(n.winner_names) = 1
        group by all
        """
    ).pl()
    df = df.filter(pl.col("country").is_not_null()).with_columns(
        name_norm=pl.col("name").map_elements(norm, return_dtype=pl.String),
        city_norm=pl.col("city").map_elements(norm, return_dtype=pl.String),
        ident_norm=pl.col("ident").str.to_lowercase().str.replace_all(r"[^0-9a-z]", ""),
    )
    df = df.sort("name", "country", "ident", "city").with_row_index("unique_id")
    df.write_parquet(RECORDS)
    return df


def candidates(df: pl.DataFrame) -> pl.DataFrame:
    """Pairs in the same country sharing a name token of 4+ characters that is not common."""
    c = duckdb.connect()
    c.register("r", df)
    return (
        c.sql(
            """
        with t as (select unique_id, country, unnest(string_split(name_norm, ' ')) as tok from r),
        t2 as (select * from t where len(tok) >= 4),
        f as (select country, tok from t2 group by all having count(*) <= 200),
        k as (select t2.* from t2 join f using (country, tok))
        select distinct a.unique_id as a, b.unique_id as b
        from k a join k b on a.country = b.country and a.tok = b.tok and a.unique_id < b.unique_id
        """
        )
        .pl()
        .join(df.select(pl.col("unique_id").alias("a"), pl.col("name_norm").alias("na")), on="a")
        .join(df.select(pl.col("unique_id").alias("b"), pl.col("name_norm").alias("nb")), on="b")
        .with_columns(
            jw=pl.struct("na", "nb").map_elements(
                lambda s: jaro_winkler(s["na"], s["nb"]), return_dtype=pl.Float64
            )
        )
    )


def jaro_winkler(a: str, b: str) -> float:
    from rapidfuzz.distance import JaroWinkler

    return JaroWinkler.similarity(a, b)


def pairs() -> None:
    if PAIRS.exists():
        raise SystemExit(f"{PAIRS} exists and is frozen")
    cfg = load()["suppliers"]
    df = records()
    cand = candidates(df)
    lo, hi = np.quantile(cand["jw"].to_numpy(), [1 / 3, 2 / 3])
    cand = cand.with_columns(
        band=pl.when(pl.col("jw") < lo).then(0).when(pl.col("jw") < hi).then(1).otherwise(2)
    )
    per = cfg["pairs"] // 3
    picked = pl.concat(
        [cand.filter(pl.col("band") == b).sample(per, seed=cfg["seed"] + b) for b in range(3)]
    ).sample(fraction=1, shuffle=True, seed=cfg["seed"])
    cols = ["unique_id", "name", "country", "city", "ident"]
    a = df.select(cols).rename({c: f"a_{c}" for c in cols})
    b = df.select(cols).rename({c: f"b_{c}" for c in cols})
    out = (
        picked.join(a, left_on="a", right_on="a_unique_id")
        .join(b, left_on="b", right_on="b_unique_id")
        .with_row_index("pair_id", offset=1)
        .select(
            "pair_id",
            "a",
            "b",
            "band",
            "a_name",
            "a_country",
            "a_city",
            "a_ident",
            "b_name",
            "b_country",
            "b_city",
            "b_ident",
        )
    )
    out.write_csv(PAIRS)
    meta = {"candidates": len(cand), "tercile_cuts": [float(lo), float(hi)], "records": len(df)}
    (ROOT / "gold/supplier_pairs.meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(f"{len(out)} pairs from {len(cand)} candidates, {len(df)} records")
    pairs_page()


def pairs_page() -> None:
    """(Re)build the label page from the frozen pairs file."""
    out = pl.read_csv(PAIRS, infer_schema_length=0).with_columns(pl.col("pair_id").cast(pl.Int64))
    shown = out.rename({"a_ident": "a_id", "b_ident": "b_id"}).drop("a", "b", "band")
    rows = json.dumps(shown.to_dicts(), ensure_ascii=False)
    safe = rows.replace("<", "\\u003c").replace("\u2028", " ").replace("\u2029", " ")
    page = DATA / "label/suppliers.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text((ROOT / "src/pairs.html").read_text().replace("__ROWS__", safe))
    print(f"{len(out)} pairs -> {page}")


def link() -> None:
    from splink import Linker, SettingsCreator, block_on
    from splink import comparison_library as cl
    from splink.backends.duckdb import DuckDBAPI

    df = pl.read_parquet(RECORDS) if RECORDS.exists() else records()
    df = df.with_columns(
        first_tok=pl.col("name_norm").str.split(" ").list.first(),
        ident_norm=pl.when(pl.col("ident_norm").str.len_chars() >= 5).then(pl.col("ident_norm")),
    )
    api = DuckDBAPI()
    sdf = api.register(df.to_arrow(), dataset_display_name="suppliers")
    settings = SettingsCreator(
        link_type="dedupe_only",
        unique_id_column_name="unique_id",
        comparisons=[
            cl.JaroAtThresholds("name_norm", [0.98, 0.94, 0.88]),
            cl.ExactMatch("ident_norm"),
            cl.JaroWinklerAtThresholds("city_norm", [0.92]),
        ],
        blocking_rules_to_generate_predictions=[
            block_on("country", "first_tok"),
            block_on("country", "ident_norm"),
        ],
        retain_intermediate_calculation_columns=False,
    )
    linker = Linker(sdf, settings, log_level=30)
    linker.training.estimate_probability_two_random_records_match(
        [block_on("country", "ident_norm")], recall=0.7
    )
    linker.training.estimate_u_using_random_sampling(max_pairs=2e6, seed=1)
    linker.training.estimate_parameters_using_expectation_maximisation(
        block_on("country", "first_tok")
    )
    linker.training.estimate_parameters_using_expectation_maximisation(
        block_on("country", "ident_norm")
    )
    thr = load()["suppliers"]["threshold"]
    pred = linker.inference.predict(threshold_match_probability=thr)
    clusters = linker.clustering.cluster_pairwise_predictions_at_threshold(pred, thr)
    cl_df = pl.from_arrow(clusters.as_duckdbpyrelation().arrow())
    out = cl_df.select(
        "unique_id", pl.col("cluster_id").cast(pl.String).alias("cluster"), "name", "country"
    )
    out.write_parquet(OUT)
    (ROOT / "docs/supplier_model.json").write_text(
        json.dumps(linker.misc.save_model_to_json(), indent=1, default=str)
    )
    print(f"{len(out)} records in {out['cluster'].n_unique()} clusters -> {OUT}")


def f1(pred: list[bool], gold: list[bool]) -> dict:
    tp = sum(p and g for p, g in zip(pred, gold, strict=False))
    fp = sum(p and not g for p, g in zip(pred, gold, strict=False))
    fn = sum(g and not p for p, g in zip(pred, gold, strict=False))
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return {
        "precision": prec,
        "recall": rec,
        "f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0,
    }


def score() -> None:
    labels = json.loads(LABELS.read_text())
    labels = labels.get("answers", labels)  # files saved by the label page wrap answers
    p = pl.read_csv(PAIRS, infer_schema_length=0).with_columns(
        pl.col("a", "b", "pair_id").cast(pl.Int64)
    )
    p = p.with_columns(
        label=pl.col("pair_id")
        .cast(pl.String)
        .replace_strict({k: v["label"] for k, v in labels.items()}, default=None)
    )
    p = p.filter(pl.col("label").is_in(["same", "different"]))
    cl_map = dict(pl.read_parquet(OUT).select("unique_id", "cluster").iter_rows())
    gold = (p["label"] == "same").to_list()
    base = [
        x.strip().lower() == y.strip().lower()
        for x, y in zip(p["a_name"], p["b_name"], strict=False)
    ]
    sys_ = [
        cl_map.get(a) is not None and cl_map.get(a) == cl_map.get(b)
        for a, b in zip(p["a"], p["b"], strict=False)
    ]
    rng = np.random.default_rng(0)
    res = {}
    for name, pred in {"exact_lower": base, "splink": sys_}.items():
        point = f1(pred, gold)
        boots = []
        for _ in range(2000):
            ix = rng.integers(0, len(gold), len(gold))
            boots.append(f1([pred[i] for i in ix], [gold[i] for i in ix])["f1"])
        point["f1_ci95"] = [float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))]
        res[name] = point
    res["n"] = len(gold)
    audit = ROOT / "eval/supplier_audit.json"
    if audit.exists():
        res["labels"] = "language model (llm.pairs_model), human-audited (A21)"
        res["audit"] = json.loads(audit.read_text())
    (ROOT / "eval/supplier_scores.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["cities", "pairs", "page", "link", "score"])
    {"cities": cities, "pairs": pairs, "page": pairs_page, "link": link, "score": score}[
        ap.parse_args().step
    ]()
