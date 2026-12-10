"""Practice set, expansion candidates and the frozen gold sample."""

import argparse
import datetime as dt
import heapq
import json
from pathlib import Path

import numpy as np
import polars as pl

from src import buyers
from src.config import DATA, ROOT, load

SHOWN = [
    "publication_number",
    "publication_date",
    "language",
    "title",
    "title_en",
    "lot_titles",
    "description",
    "buyer_names",
    "buyer_countries",
    "source_url",
]
PRACTICE = ROOT / "gold" / "practice_ids.json"
END = dt.date(2026, 11, 23)  # the corpus must reach at least this day
SAMPLE = ROOT / "gold" / "sample.csv"


def corpus(scope: str) -> pl.DataFrame:
    files = sorted((DATA / "ted" / scope).glob("*/*.parquet"))
    if not files:
        raise SystemExit(f"no {scope} files yet")
    return (
        pl.read_parquet(files)
        .filter(pl.col("schema_era") == "eforms")
        .unique("publication_number", keep="first", maintain_order=True)
    )


def mark_seed(df: pl.DataFrame, routes: dict, kept: set) -> pl.DataFrame:
    names = [k for k, r in routes.items() if r["seed"]]
    by_route = df["routes"].list.eval(pl.element().is_in(names)).list.any().fill_null(False)
    by_buyer = [
        any((buyers.norm(b), c) in kept for b in bs or [] for c in cs or [])
        for bs, cs in df.select("buyer_names", "buyer_countries").iter_rows()
    ]
    return df.with_columns(seed=by_route | pl.Series(by_buyer, dtype=pl.Boolean))


def nearest(parts, centroids: np.ndarray, seed_ids: set, size: int) -> list[tuple[float, str]]:
    """Top `size` non-seed ids by highest cosine to any centroid, streaming over parts."""
    heap: list[tuple[float, str]] = []
    for ids, v in parts:
        if not len(ids):
            continue
        best = (v.astype(np.float32) @ centroids.T).max(1)
        for s, i in zip(best.tolist(), ids.tolist(), strict=True):
            if i in seed_ids:
                continue
            if len(heap) < size:
                heapq.heappush(heap, (s, i))
            elif (s, i) > heap[0]:
                heapq.heapreplace(heap, (s, i))
    return sorted(heap, reverse=True)


def draw(df: pl.DataFrame, n: int, rng, used: set) -> pl.DataFrame:
    """n random notices, at most one per procedure across every draw sharing `used`."""
    df = df.sort("publication_number")
    rows = []
    for i in rng.permutation(len(df)).tolist():
        key = df["procedure_id"][i] or df["publication_number"][i]
        if key not in used:
            used.add(key)
            rows.append(i)
            if len(rows) == n:
                return df[rows]
    raise SystemExit(f"only {len(rows)} of {n} available")


def split(df: pl.DataFrame, n_test: int) -> pl.DataFrame:
    """Latest notices are test. The date boundary never falls inside a day."""
    df = df.sort("publication_date", "publication_number")
    cut = df["publication_date"][len(df) - n_test]
    return df.with_columns(
        split=pl.when(pl.col("publication_date") >= cut)
        .then(pl.lit("test"))
        .otherwise(pl.lit("train"))
    )


def page(df: pl.DataFrame, out: Path, name: str) -> None:
    from src.translate import cached  # English reading aid (A20), when translated

    recs = df.select(SHOWN).to_dicts()
    en = cached([r["publication_number"] for r in recs])
    for r in recs:
        r["en"] = en.get(r["publication_number"])
    rows = json.dumps(recs, default=str, ensure_ascii=False)
    html = (ROOT / "src" / "label.html").read_text()
    out.parent.mkdir(parents=True, exist_ok=True)
    # "<" is escaped so notice text can never close the script element.
    safe = rows.replace("<", "\\u003c").replace("\u2028", " ").replace("\u2029", " ")
    out.write_text(html.replace("__NAME__", name).replace("__ROWS__", safe))


def practice(cfg: dict) -> None:
    rng = np.random.default_rng(cfg["gold"]["seed"] + 1)
    df = draw(corpus("pool"), cfg["gold"]["practice"], rng, set())
    PRACTICE.write_text(json.dumps(sorted(df["publication_number"].to_list())) + "\n")
    page(df, DATA / "label" / "practice.html", "practice")


def check_complete(done: list[Path], start: dt.date) -> None:
    """Every day from scope start to the last one fetched must be fetched and embedded."""
    days = [dt.date.fromisoformat(f.stem[:10]) for f in (DATA / "ted/full/day").glob("*.parquet")]
    got = {dt.date.fromisoformat(f.stem[:10]) for f in done}
    if not days or len(days) != (max(days) - start).days + 1:
        raise SystemExit("full corpus has missing days")
    if max(days) < END:
        raise SystemExit(f"full corpus stops at {max(days)}, before the freeze date {END}")
    if got != set(days):
        raise SystemExit("embeddings are incomplete")


def sample(cfg: dict) -> None:
    if SAMPLE.exists():
        raise SystemExit("gold/sample.csv is frozen")
    kept = buyers.reviewed()
    from sklearn.cluster import MiniBatchKMeans

    done = sorted((DATA / "embed").glob("*.npz"))
    check_complete(done, cfg["scope"]["start"])
    full = mark_seed(corpus("full"), cfg["routes"], kept)
    seed_ids = set(full.filter("seed")["publication_number"])

    def parts():
        for f in done:
            z = np.load(f)
            yield z["ids"], z["v"]

    sv = np.concatenate([v[np.array([i in seed_ids for i in ids], bool)] for ids, v in parts()])
    e = cfg["expansion"]
    km = MiniBatchKMeans(e["centroids"], random_state=e["seed"], n_init=3).fit(
        sv.astype(np.float32)
    )
    c = km.cluster_centers_
    c = c / np.linalg.norm(c, axis=1, keepdims=True)
    top = nearest(parts(), c, seed_ids, e["size"])
    pl.DataFrame(top, schema=["similarity", "publication_number"], orient="row").write_parquet(
        DATA / "expansion.parquet"
    )
    g = cfg["gold"]
    rng = np.random.default_rng(g["seed"])
    held = json.loads(PRACTICE.read_text())
    used = set(full.filter(pl.col("publication_number").is_in(held))["procedure_id"].drop_nulls())
    full = full.filter(~pl.col("publication_number").is_in(held))
    seed = full.filter("seed")
    strata = {
        "seed_inside": seed.filter(~pl.col("outside_35")),
        "seed_outside": seed.filter("outside_35"),
        "expansion": full.filter(pl.col("publication_number").is_in([i for _, i in top])),
    }
    picked = split(
        pl.concat(
            [draw(d, g[k], rng, used).with_columns(stratum=pl.lit(k)) for k, d in strata.items()]
        ),
        g["test"],
    )
    picked.select("publication_number", "publication_date", "stratum", "split").write_csv(SAMPLE)
    print({k: len(d) for k, d in strata.items()})
    pages(cfg)


def pages(cfg: dict) -> None:
    """(Re)build the gold label pages from the frozen sample, with translations if cached."""
    picked = pl.read_csv(SAMPLE, columns=["publication_number", "split"])
    full = corpus("full").join(picked, on="publication_number")
    for s in ("train", "test"):
        d = full.filter(pl.col("split") == s).sort("publication_number")
        seed = cfg["gold"]["seed"]
        page(d.sample(fraction=1, shuffle=True, seed=seed), DATA / f"label/{s}.html", s)


def agreement(cfg: dict) -> None:
    """Label pages for measuring agreement (added 2026-11-29). Neither shows any earlier label.

    relabel: 100 gold notices for the same person, at least a week later if possible,
      60 from seed_outside (the stratum behind the headline), 20 seed_inside, 20 expansion,
      half train and half test. Saved as gold/labels-relabel.json.
    second: the 202 test notices for a second labeller who has read
      docs/labelling_guideline.md. Saved as gold/labels-second.json.
    Score with: python -m src.agreement
    """
    picked = pl.read_csv(SAMPLE)
    rng = np.random.default_rng(20261129)
    want = {"seed_outside": 30, "seed_inside": 10, "expansion": 10}
    ids_ = []
    for st, sp in sorted(picked.select("stratum", "split").unique().iter_rows()):
        g = picked.filter((pl.col("stratum") == st) & (pl.col("split") == sp))
        p = sorted(g["publication_number"].to_list())
        ids_ += [p[i] for i in rng.choice(len(p), want[st], replace=False)]
    full = corpus("full")
    rel = full.filter(pl.col("publication_number").is_in(ids_)).sort("publication_number")
    page(rel.sample(fraction=1, shuffle=True, seed=7), DATA / "label/relabel.html", "relabel")
    (ROOT / "gold/relabel_ids.json").write_text(json.dumps(sorted(ids_)) + "\n")
    te = picked.filter(pl.col("split") == "test")["publication_number"].to_list()
    sec = full.filter(pl.col("publication_number").is_in(te)).sort("publication_number")
    page(sec.sample(fraction=1, shuffle=True, seed=11), DATA / "label/second.html", "second")
    print(f"{len(ids_)} -> data/label/relabel.html; {sec.height} -> data/label/second.html")
    _ = cfg


CONFIRM = ROOT / "gold/confirm_sample.csv"


def confirm(cfg: dict) -> None:
    """Confirmation sample (added 2026-12-10; plan in docs/CONFIRMATION.md, to be registered
    before any label). Drawn from notices published after the estimate freeze, which no model
    was fit on and no one has labelled: data/new_population.parquet from src.refresh. Same
    strata as the gold set at a third of its size, one notice per procedure. Two pages: one
    for the original labeller, one for a second labeller; neither shows any model output."""
    if CONFIRM.exists():
        raise SystemExit("gold/confirm_sample.csv is frozen")
    c = cfg["confirm"]
    pop = pl.read_parquet(DATA / "new_population.parquet").filter(
        pl.col("publication_date").is_between(c["first_day"], c["last_day"])
    )
    rng = np.random.default_rng(c["seed"])
    used: set = set()
    picked = pl.concat(
        [
            draw(
                pop.filter(pl.col("stratum") == k).sort("publication_number"), n, rng, used
            ).with_columns(stratum=pl.lit(k))
            for k, n in c["strata"].items()
        ]
    ).select("publication_number", "publication_date", "stratum")
    picked.write_csv(CONFIRM)
    confirm_pages(cfg)


def confirm_pages(cfg: dict) -> None:
    """(Re)build the two confirmation label pages from the frozen sample, with translations."""
    c = cfg["confirm"]
    picked = pl.read_csv(CONFIRM)
    ids = picked["publication_number"].to_list()
    full = corpus("full").filter(pl.col("publication_number").is_in(ids))
    full = full.sort("publication_number")
    page(
        full.sample(fraction=1, shuffle=True, seed=c["seed"]),
        DATA / "label/confirm.html",
        "confirm",
    )
    page(
        full.sample(fraction=1, shuffle=True, seed=c["seed"] + 1),
        DATA / "label/confirm-second.html",
        "confirm-second",
    )
    print(f"{picked.height} -> data/label/confirm.html, data/label/confirm-second.html")
    print(dict(picked.group_by("stratum").len().iter_rows()))


def ids(cfg: dict) -> None:
    """One id file per split, for the LLM systems (python -m src.llm ... --ids FILE)."""
    d = DATA / "ids"
    d.mkdir(exist_ok=True)
    picked = pl.read_csv(SAMPLE)
    for s in ("train", "test"):
        p = picked.filter(pl.col("split") == s)["publication_number"].to_list()
        (d / f"{s}.txt").write_text("\n".join(p) + "\n")
    _ = cfg


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "what",
        choices=["practice", "sample", "pages", "ids", "agreement", "confirm", "confirm_pages"],
    )
    globals()[ap.parse_args().what](load())
