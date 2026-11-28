"""A23 (exploratory, after H2 was seen): translate the query before the keyword search.

  python -m src.search_xl translate   the language model translates each non-English query (en, de, pl)
  python -m src.search_xl pool        new unjudged ES/PT-query x DE/PL-notice pairs -> page
  python -m src.search_xl score       H2 for the frozen and the translated systems

Diagnosis behind it: a Spanish query shares almost no words with a German notice, so BM25
adds noise to the hybrid and pushes dense matches out of the top 10. The fix gives BM25
the query in English, German and Polish as well. Only the query text is translated, never
"what counts". Not a confirmatory result: designed after H2 was seen and scored on the
same queries. Frozen systems in src/search.py are untouched.
"""

import argparse
import json

import numpy as np
import polars as pl
from pydantic import BaseModel

from src import embed
from src.config import ROOT, load
from src.search import Index, queries, rrf, top

TRANSLATED = ROOT / "eval/queries_translated.json"
NEW_POOL = ROOT / "gold/retrieval_xl_pool.csv"
NEW_LABELS = ROOT / "gold/retrieval_xl_labels.json"
H2_LABELS = ROOT / "gold/retrieval_h2_labels.json"
SYSTEM = (
    "Translate a short search query about public procurement into English, German and "
    "Polish, using the words a procurement notice in that language would use. Return only "
    "the translated query in each language, no explanation."
)


class Translated(BaseModel):
    en: str
    de: str
    pl: str


def translate() -> None:
    import anthropic

    from src.llm import env_key

    env_key()
    model = load()["llm"]["translate_model"]
    client = anthropic.Anthropic(max_retries=6)
    out = json.loads(TRANSLATED.read_text()) if TRANSLATED.exists() else {}
    for q in queries():
        if q["lang"] == "en" or q["id"] in out:
            continue
        resp = client.messages.parse(
            model=model,
            max_tokens=512,
            system=SYSTEM,
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": q["q"]}],
            output_format=Translated,
        )
        out[q["id"]] = {"q": q["q"], **resp.parsed_output.model_dump(), "model": resp.model}
        print(q["id"], out[q["id"]])
    TRANSLATED.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")


def run_xl(ix: Index, q: dict, tr: dict, depth: int) -> dict[str, list[int]]:
    """The frozen three plus the translated-query variants."""
    got = ix.run(q["q"], depth)
    t = tr.get(q["id"])
    if not t:
        return got
    multi = " ".join([q["q"], t["en"], t["de"], t["pl"]])
    qv = embed.encode(ix.model, [q["q"]], ix.cfg["embed"])[0].astype(np.float32)
    d = top(ix.vectors.astype(np.float32) @ qv + 2.0, depth)
    got["bm25_title_en_xl"] = top(ix.bm25_en.scores(t["en"]), depth)
    sparse = top(ix.bm25_all.scores(multi), depth)
    got["hybrid_xl"] = rrf([sparse, d], ix.cfg["search"]["rrf_k"], depth)
    return got


def h2_rows(ix: Index) -> list[dict]:
    cfg = load()
    tr = json.loads(TRANSLATED.read_text())
    ids = ix.df["publication_number"]
    lang = dict(zip(ids, ix.df["language"], strict=False))
    rows = []
    for q in queries():
        if q["lang"] not in ("es", "pt"):
            continue
        for name, ranked in run_xl(ix, q, tr, cfg["search"]["top_k"]).items():
            for rank, i in enumerate(ranked):
                p = ids[i]
                if lang.get(p) in ("deu", "pol"):
                    rows.append({"query_id": q["id"], "system": name, "rank": rank, "pub": p})
    return rows


def unwrap(p) -> dict:
    raw = json.loads(p.read_text())
    return raw.get("answers", raw)


def pool() -> None:
    if NEW_POOL.exists():
        raise SystemExit(f"{NEW_POOL} exists and is frozen")
    ix = Index(load())
    judged = set(unwrap(H2_LABELS))
    new = sorted(
        {(r["query_id"], r["pub"]) for r in h2_rows(ix)} - {tuple(k.split("|")) for k in judged}
    )
    df = pl.DataFrame(new, schema=["query_id", "publication_number"], orient="row")
    df.write_csv(NEW_POOL)
    from src.search import pool_page

    pool_page(pool=NEW_POOL, out_name="retrieval-xl.html")
    print(f"{df.height} new pairs to grade")


def score() -> None:
    ix = Index(load())
    g = {k: v["grade"] for k, v in unwrap(H2_LABELS).items()}
    if NEW_LABELS.exists():
        g |= {k: v["grade"] for k, v in unwrap(NEW_LABELS).items() if v.get("grade") is not None}
    rows = pl.DataFrame(h2_rows(ix)).with_columns(
        grade=pl.struct("query_id", "pub").map_elements(
            lambda s: g.get(f"{s['query_id']}|{s['pub']}"), return_dtype=pl.Int64
        )
    )
    unjudged = rows.filter(pl.col("grade").is_null()).height
    rel = {k.split("|")[0] for k, v in g.items() if v == 2}
    orig = {k.split("|")[0] for k, v in unwrap(H2_LABELS).items() if v["grade"] == 2}
    hits = (
        rows.group_by("system", "query_id")
        .agg((pl.col("grade") == 2).any().alias("hit"))
        .filter(pl.col("query_id").is_in(sorted(rel)))
    )
    out = {}
    for name in ["bm25_title_en", "dense", "hybrid", "bm25_title_en_xl", "hybrid_xl"]:
        h = hits.filter(pl.col("system") == name)
        n_hit = int(h["hit"].sum())
        n_orig = int(h.filter(pl.col("query_id").is_in(sorted(orig)))["hit"].sum())
        out[name] = {
            "hits": n_hit,
            "eligible": len(rel),
            "h2": n_hit / len(rel),
            "h2_original_queries": n_orig / len(orig),
        }
    res = {
        "exploratory": True,
        "amendment": "A23",
        "eligible_queries": sorted(rel),
        "original_eligible": sorted(orig),
        "unjudged_pairs_counted_as_miss": unjudged,
        "systems": out,
    }
    (ROOT / "eval/retrieval_xl.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["translate", "pool", "score"])
    {"translate": translate, "pool": pool, "score": score}[ap.parse_args().step]()
