"""Flag notices published after the estimate freeze, for the site only (added 2026-12-10).

The estimate (eval/hidden_demand.json) stays on notices up to estimate.last_day. Later
notices get the same treatment the frozen population had, so the explorer and the trends
can keep growing:
  seed       a seed route or a reviewed defence buyer (gold.mark_seed)
  near-seed  not seed, but at least as close to a seed centroid as the least similar notice of
             the frozen expansion (centroids recomputed exactly as gold.sample did, cached)
  flagged    seed or near-seed, and the classifier (fit on train labels only) says relevant
Writes data/positives_new.parquet with the columns of data/positives.parquet.

  python -m src.refresh      after make data-full and make embed
"""

import datetime as dt

import numpy as np
import polars as pl

from src import buyers
from src.classify import POSITIVE, labels, logreg, scored, vectors
from src.config import DATA, load
from src.gold import corpus, mark_seed

CENTROIDS = DATA / "centroids.npy"


def centroids(cfg: dict, seed_ids: set) -> np.ndarray:
    """The 256 seed centroids of gold.sample: same vectors, same seed, same k-means."""
    if CENTROIDS.exists():
        return np.load(CENTROIDS)
    from sklearn.cluster import MiniBatchKMeans

    parts = []
    for f in sorted((DATA / "embed").glob("*.npz")):
        z = np.load(f)
        keep = np.array([str(i) in seed_ids for i in z["ids"]], bool)
        if keep.any():
            parts.append(z["v"][keep])
    sv = np.concatenate(parts)
    e = cfg["expansion"]
    km = MiniBatchKMeans(e["centroids"], random_state=e["seed"], n_init=3).fit(
        sv.astype(np.float32)
    )
    c = km.cluster_centers_
    c = c / np.linalg.norm(c, axis=1, keepdims=True)
    np.save(CENTROIDS, c)
    return c


def main() -> None:
    cfg = load()
    last = dt.date.fromisoformat(str(cfg["estimate"]["last_day"]))
    kept = buyers.reviewed()
    full = corpus("full")
    old = mark_seed(full.filter(pl.col("publication_date") <= last), cfg["routes"], kept)
    new = mark_seed(full.filter(pl.col("publication_date") > last), cfg["routes"], kept)
    c = centroids(cfg, set(old.filter("seed")["publication_number"]))
    cut = pl.read_parquet(DATA / "expansion.parquet")["similarity"].min()
    ids = new["publication_number"].to_list()
    v = vectors(ids)
    has = np.abs(v).sum(1) > 0
    if not has.all():
        print(f"{(~has).sum():,} new notices have no embedding yet; run make embed first")
    sim = (v @ c.T).max(1)
    new = new.with_columns(sim=pl.Series(sim), embedded=pl.Series(has)).with_columns(
        stratum=pl.when("seed")
        .then(pl.when("outside_35").then(pl.lit("seed_outside")).otherwise(pl.lit("seed_inside")))
        .when(pl.col("sim") >= cut)
        .then(pl.lit("expansion"))
        .otherwise(None)
    )
    pop = new.filter(pl.col("stratum").is_not_null() & pl.col("embedded"))
    tr = scored(labels("train"))
    clf = logreg().fit(
        vectors(tr["publication_number"].to_list()), tr["label"].is_in(list(POSITIVE)).to_numpy()
    )
    score = clf.predict_proba(vectors(pop["publication_number"].to_list()))[:, 1]
    pop = pop.with_columns(score=pl.Series(score))
    pop.select(
        "publication_number", "publication_date", "procedure_id", "stratum", "score"
    ).write_parquet(
        DATA / "new_population.parquet"
    )  # every seed or near-seed notice after the freeze: the confirmation sample's frame
    pos = pop.filter(pl.col("score") >= cfg["classifier"]["threshold"])
    pos.select("publication_number", "score", "stratum").write_parquet(
        DATA / "positives_new.parquet"
    )
    print(
        f"{new.height:,} notices after {last}: {pop.height:,} seed or near-seed, "
        f"{pos.height:,} flagged -> data/positives_new.parquet"
    )
    print(dict(pos.group_by("stratum").len().iter_rows()))


if __name__ == "__main__":
    main()
