"""Score the confirmation round (plan: docs/CONFIRMATION.md). Run once, after both label files
exist; nothing here is tuned on the confirmation labels.

  gold/labels-confirm.json          the original labeller, on gold/confirm_sample.csv
  gold/labels-confirm-second.json   a second labeller, same notices
  python -m src.confirm             -> eval/confirmation.json

Reports, on notices published after the estimate freeze: classifier precision and recall;
the hidden share H with the frozen classifier and precision from the confirmation labels;
the label-only share; the prediction-powered share; and Cohen's kappa between the labellers.
Labels used for H: the original labeller's (the same person as the gold set), as registered.
"""

import json

import numpy as np
import polars as pl

from src import agreement
from src.classify import POSITIVE, boot_prf, estimate, ppi
from src.config import DATA, ROOT, load
from src.gold import CONFIRM, corpus


def main() -> None:
    first = agreement.answers("confirm")
    second = agreement.answers("confirm-second")
    if not first:
        raise SystemExit("gold/labels-confirm.json is missing")
    sample = pl.read_csv(CONFIRM)
    pop = pl.read_parquet(DATA / "new_population.parquet")
    thr = load()["classifier"]["threshold"]
    pop = pop.with_columns(pred=pl.col("score") >= thr)
    full = corpus("full").filter(pl.col("publication_number").is_in(pop["publication_number"]))
    pop = pop.join(full.select("publication_number", "outside_35"), on="publication_number")
    lab = (
        sample.join(pop.select("publication_number", "pred", "outside_35"), on="publication_number")
        .with_columns(label=pl.col("publication_number").replace_strict(first, default=None))
        .filter(pl.col("label").is_not_null() & (pl.col("label") != "cannot_tell"))
    )
    gold = lab["label"].is_in(list(POSITIVE)).to_numpy()
    pred = lab["pred"].to_numpy()
    st = lab["stratum"].to_numpy()
    pos = pop.filter("pred")
    n_pos = dict(pos.group_by("stratum").len().iter_rows())
    n_out = {s: (n if s != "seed_inside" else 0) for s, n in n_pos.items()}
    test = {s: gold[(st == s) & pred] for s in n_pos}
    sizes = dict(pop.group_by("stratum").len().iter_rows())
    rate = {s: gold[st == s].mean() for s in sizes if (st == s).any()}
    lo = sum(sizes[s] * rate[s] for s in ("seed_outside", "expansion") if s in rate) / sum(
        sizes[s] * rate[s] for s in rate
    )
    rng = np.random.default_rng(0)
    boots = []
    for _ in range(2000):
        r = {}
        for s in rate:
            g = gold[st == s]
            r[s] = g[rng.integers(0, len(g), len(g))].mean()
        den = sum(sizes[s] * r[s] for s in r)
        boots.append(sum(sizes[s] * r[s] for s in ("seed_outside", "expansion") if s in r) / den)
    te = lab.select("publication_number", "stratum", "label")
    pop_ppi = pop.with_columns(outside_all=pl.col("outside_35"))
    out = {
        "n_labelled": lab.height,
        "classifier": boot_prf(pred, gold),
        "H": estimate(n_pos, n_out, test),
        "label_only": {
            "share": float(lo),
            "ci95": [float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))],
        },
        "ppi": ppi(pop_ppi, te, pred)["outside_35"],
        "agreement": agreement.compare(first, second) if second else None,
        "population": sizes,
    }
    (ROOT / "eval/confirmation.json").write_text(json.dumps(out, indent=1, default=float) + "\n")
    print(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    main()
