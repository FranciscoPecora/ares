"""Search (A12): BM25 baseline, dense bge-m3, hybrid by reciprocal rank fusion.

  python -m src.search query "sistemas antidrones"   ad-hoc, prints the top 10 of each system
  python -m src.search pool                          judging pool for eval/queries.yaml
  python -m src.search score                         nDCG@10, recall@10, H2 from the judgements

Corpus: eForms pool notices plus the expansion (data/expansion.parquet, once drawn).
"""

import argparse
import json
import math
import re
import unicodedata
from functools import cached_property

import numpy as np
import polars as pl
import yaml
from scipy import sparse

from src import embed
from src.config import DATA, ROOT, load
from src.gold import SHOWN, corpus

QUERIES = ROOT / "eval/queries.yaml"
POOL = ROOT / "gold/retrieval_pool.csv"
JUDGED = ROOT / "gold/retrieval_labels.json"
RESULTS = ROOT / "eval/results.csv"
SYSTEMS = ("bm25_title_en", "dense", "hybrid")
WORD = re.compile(r"\w\w+")


def tokens(s: str | None) -> list[str]:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return WORD.findall("".join(c for c in s if not unicodedata.combining(c)))


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.2, b: float = 0.75):
        vocab: dict[str, int] = {}
        rows, cols, vals = [], [], []
        for i, d in enumerate(docs):
            counts: dict[int, int] = {}
            for t in tokens(d):
                j = vocab.setdefault(t, len(vocab))
                counts[j] = counts.get(j, 0) + 1
            rows += [i] * len(counts)
            cols += counts.keys()
            vals += counts.values()
        tf = sparse.csr_matrix(
            (vals, (rows, cols)), shape=(len(docs), len(vocab)), dtype=np.float32
        )
        dl = np.asarray(tf.sum(1)).ravel()
        df = np.bincount(tf.indices, minlength=len(vocab))
        idf = np.log(1 + (len(docs) - df + 0.5) / (df + 0.5)).astype(np.float32)
        tf = tf.tocoo()
        norm = k1 * (1 - b + b * dl[tf.row] / max(dl.mean(), 1e-9))
        w = idf[tf.col] * tf.data * (k1 + 1) / (tf.data + norm)
        self.w = sparse.csc_matrix((w, (tf.row, tf.col)), shape=tf.shape)
        self.vocab = vocab

    def scores(self, q: str) -> np.ndarray:
        cols = [self.vocab[t] for t in set(tokens(q)) if t in self.vocab]
        if not cols:
            return np.zeros(self.w.shape[0], np.float32)
        return np.asarray(self.w[:, cols].sum(1)).ravel()


def top(scores: np.ndarray, k: int) -> list[int]:
    k = min(k, len(scores))
    idx = np.argpartition(-scores, k - 1)[:k]
    return [int(i) for i in idx[np.argsort(-scores[idx], kind="stable")] if scores[i] > 0]


def rrf(rankings: list[list[int]], k: int, depth: int) -> list[int]:
    s: dict[int, float] = {}
    for r in rankings:
        for rank, i in enumerate(r):
            s[i] = s.get(i, 0.0) + 1.0 / (k + rank + 1)
    return sorted(s, key=lambda i: (-s[i], i))[:depth]


class Index:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        df = corpus("pool")
        exp = DATA / "expansion.parquet"
        if exp.exists():
            ids = set(pl.read_parquet(exp)["publication_number"])
            full = pl.concat([corpus("full").filter(pl.col("publication_number").is_in(ids))])
            df = pl.concat([df, full.select(df.columns)]).unique("publication_number", keep="first")
        self.df = df.sort("publication_number")
        e = cfg["embed"]
        self.text = embed.texts(self.df, e)
        self.title_en = self.df["title_en"].fill_null("").to_list()

    @cached_property
    def bm25_en(self) -> BM25:
        return BM25(self.title_en)

    @cached_property
    def bm25_all(self) -> BM25:
        return BM25([a + " \n" + b for a, b in zip(self.text, self.title_en, strict=False)])

    @cached_property
    def vectors(self) -> np.ndarray:
        want = {p: i for i, p in enumerate(self.df["publication_number"])}
        v = np.zeros((len(want), 1024), np.float16)
        got = np.zeros(len(want), bool)
        for f in sorted((DATA / "embed").glob("*.npz")):
            z = np.load(f)
            for p, row in zip(z["ids"], z["v"], strict=False):
                if (i := want.get(str(p))) is not None:
                    v[i], got[i] = row, True
        if not got.all():
            raise SystemExit(
                f"{(~got).sum()} corpus notices have no embedding yet; wait for make embed"
            )
        return v

    @cached_property
    def model(self):
        return embed.model(self.cfg["embed"])

    def run(self, q: str, depth: int) -> dict[str, list[int]]:
        qv = embed.encode(self.model, [q], self.cfg["embed"])[0].astype(np.float32)
        dense = self.vectors.astype(np.float32) @ qv
        d = top(dense + 2.0, depth)  # cosine can be negative; shift keeps every doc rankable
        sparse_all = top(self.bm25_all.scores(q), depth)
        return {
            "bm25_title_en": top(self.bm25_en.scores(q), depth),
            "dense": d,
            "hybrid": rrf([sparse_all, d], self.cfg["search"]["rrf_k"], depth),
        }


def queries() -> list[dict]:
    return yaml.safe_load(QUERIES.read_text())["queries"]


def pool() -> None:
    if POOL.exists():
        raise SystemExit(f"{POOL} exists and is frozen")
    cfg = load()
    ix = Index(cfg)
    depth = cfg["search"]["pool_depth"]
    rng = np.random.default_rng(20261126)
    rows = []
    for q in queries():
        got = ix.run(q["q"], depth)
        union = sorted(set().union(*got.values()))
        rng.shuffle(union)
        rows += [
            {"query_id": q["id"], "publication_number": ix.df["publication_number"][i]}
            for i in union
        ]
    pl.DataFrame(rows).write_csv(POOL)
    pool_page()


def pool_page(h2: bool = False, pool=None, out_name: str | None = None) -> None:
    """(Re)build the judging page from the frozen pool, with English translations if cached.

    h2=True keeps only the pairs H2 needs: Spanish/Portuguese queries x German/Polish notices.
    """
    from src.translate import cached

    rows = pl.read_csv(pool or POOL, infer_schema_length=0)
    ids = rows["publication_number"].unique().to_list()
    shown = corpus("full").filter(pl.col("publication_number").is_in(ids)).select(SHOWN)
    qs = {q["id"]: q for q in queries()}
    joined = rows.join(shown, on="publication_number", how="left")
    if h2:
        joined = joined.filter(
            pl.col("query_id").str.slice(0, 2).is_in(["es", "pt"])
            & pl.col("language").is_in(["deu", "pol"])
        )
    items = joined.to_dicts()
    en = cached(ids)
    for r in items:
        r["query"], r["need"] = qs[r["query_id"]]["q"], qs[r["query_id"]]["need"]
        r["key"] = f"{r['query_id']}|{r['publication_number']}"
        r["en"] = en.get(r["publication_number"])
    data = json.dumps(items, default=str, ensure_ascii=False)
    safe = data.replace("<", "\\u003c").replace("\u2028", " ").replace("\u2029", " ")
    out = DATA / "label" / (out_name or ("retrieval-h2.html" if h2 else "retrieval.html"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text((ROOT / "src/judge.html").read_text().replace("__ROWS__", safe))
    nq = len({r["query_id"] for r in items})
    print(f"{len(items)} query-notice pairs for {nq} queries -> {out}")


def ndcg(grades: list[int], ideal: list[int], k: int) -> float:
    dcg = sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(grades[:k]))
    best = sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(sorted(ideal, reverse=True)[:k]))
    return dcg / best if best else float("nan")


def score() -> None:
    cfg = load()
    k = cfg["search"]["top_k"]
    judged = {key: v["grade"] for key, v in json.loads(JUDGED.read_text()).items()}
    ix = Index(cfg)
    ids = ix.df["publication_number"]
    lang = dict(zip(ids, ix.df["language"], strict=False))
    per = []
    for q in queries():
        g = {p.split("|")[1]: v for p, v in judged.items() if p.startswith(q["id"] + "|")}
        got = ix.run(q["q"], k)
        for name, ranked in got.items():
            pubs = [ids[i] for i in ranked]
            grades = [g.get(p, 0) for p in pubs]
            rel = [p for p, v in g.items() if v == 2]
            target = [p for p in rel if lang.get(p) in ("deu", "pol")]
            per.append(
                {
                    "query_id": q["id"],
                    "lang": q["lang"],
                    "system": name,
                    "ndcg10": ndcg(grades, list(g.values()), k),
                    "recall10": len(set(pubs) & set(rel)) / len(rel) if rel else float("nan"),
                    "h2_eligible": bool(target) and q["lang"] in ("es", "pt"),
                    "h2_hit": bool(set(pubs) & set(target)),
                }
            )
    df = pl.DataFrame(per)
    audit = ROOT / "eval/retrieval_audit.json"
    if audit.exists() and not json.loads(audit.read_text())["passed"]:
        # A22: the grades outside H2 failed their audit, so nDCG and recall are not reported.
        df = df.with_columns(ndcg10=pl.lit(None, pl.Float64), recall10=pl.lit(None, pl.Float64))
    df.write_csv(ROOT / "eval/retrieval_per_query.csv")
    summary = (
        df.group_by("system", "lang")
        .agg(pl.col("ndcg10").fill_nan(None).mean(), pl.col("recall10").fill_nan(None).mean())
        .sort("system", "lang")
    )
    h2 = (
        df.filter(pl.col("h2_eligible"))
        .group_by("system")
        .agg(pl.col("h2_hit").mean().alias("h2"), pl.len().alias("eligible"))
    )
    print(summary)
    print(h2)
    out = {
        "per_system_lang": summary.to_dicts(),
        "h2": h2.to_dicts(),
        "es_pt_excluded": 25 - df.filter(pl.col("h2_eligible"))["query_id"].n_unique(),
    }
    (ROOT / "eval/retrieval.json").write_text(json.dumps(out, indent=1) + "\n")
    print(
        f"ES/PT queries excluded from H2 (no German or Polish grade-2 notice): "
        f"{25 - df.filter(pl.col('h2_eligible'))['query_id'].n_unique()}"
    )


def adhoc(q: str) -> None:
    ix = Index(load())
    for name, ranked in ix.run(q, 10).items():
        print(f"\n{name}")
        for i in ranked:
            r = ix.df.row(i, named=True)
            print(f"  {r['publication_number']:>12} {r['language']} {(r['title'] or '')[:90]}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["query", "pool", "page", "page-h2", "score"])
    ap.add_argument("text", nargs="?")
    a = ap.parse_args()
    if a.step == "query":
        adhoc(a.text)
    else:
        steps = {"pool": pool, "page": pool_page, "score": score}
        steps["page-h2"] = lambda: pool_page(h2=True)
        steps[a.step]()
