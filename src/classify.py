"""Week 3: classifiers compared, hidden-demand estimate (SPEC section 3, A1, A2, A7, A9).

  python -m src.classify dev     cross-validated scores on train only (tune here)
  python -m src.classify test    score the test split ONCE per release -> eval/results.csv
  python -m src.classify share   H and H_all with stratified bootstrap 95% intervals

Labels: gold/labels-train.json and gold/labels-test.json, exported from the label pages.
Positive = defence_core or dual_use. cannot_tell is dropped and counted (A7).
"""

import argparse
import datetime as dt
import json
import subprocess

import numpy as np
import polars as pl
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict

from src import baselines, embed
from src.buyers import reviewed
from src.config import DATA, ROOT, load, outside
from src.gold import SAMPLE, corpus, mark_seed

RESULTS = ROOT / "eval/results.csv"
POSITIVE = {"defence_core", "dual_use"}
MIN_STRATUM = 15  # SPEC 3: fewer classifier-positive test items -> merge with neighbour
NEIGHBOUR = {
    "seed_inside": "seed_outside",
    "seed_outside": "expansion",
    "expansion": "seed_outside",
}


def labels(split: str) -> pl.DataFrame:
    raw = json.loads((ROOT / f"gold/labels-{split}.json").read_text())
    raw = raw.get("answers", raw)  # files saved by the label page wrap answers
    s = pl.read_csv(SAMPLE).filter(pl.col("split") == split)
    rows = [
        {"publication_number": k, "label": v.get("label"), "caps": v.get("caps") or []}
        for k, v in raw.items()
    ]
    df = s.join(pl.DataFrame(rows), on="publication_number", how="left")
    missing = df.filter(pl.col("label").is_null()).height
    if missing:
        raise SystemExit(f"{missing} {split} notices are not labelled yet")
    return df


def vectors(ids: list[str]) -> np.ndarray:
    want = {p: i for i, p in enumerate(ids)}
    v = np.zeros((len(ids), 1024), np.float32)
    for f in sorted((DATA / "embed").glob("*.npz")):
        z = np.load(f)
        for p, row in zip(z["ids"], z["v"], strict=True):
            if (i := want.get(str(p))) is not None:
                v[i] = row
    return v


def features(ids: list[str], full: pl.DataFrame) -> pl.DataFrame:
    cfg = load()
    d = full.filter(pl.col("publication_number").is_in(ids))
    d = d.with_columns(text=pl.Series(embed.texts(d, cfg["embed"])))
    return pl.DataFrame({"publication_number": ids}).join(d, on="publication_number", how="left")


def logreg(c: float | None = None) -> LogisticRegression:
    c = load()["classifier"]["C"] if c is None else c
    return LogisticRegression(C=c, max_iter=2000, class_weight="balanced")


def llm_preds(ids: list[str]) -> list[bool | None]:
    model = load()["llm"]["bulk_model"]
    d = DATA / "llm/relevance" / model
    out = []
    for p in ids:
        f = d / f"{p}.json"
        r = json.loads(f.read_text())["result"] if f.exists() else None
        out.append(None if r is None else r["label"] in POSITIVE)
    return out


def prf(pred: np.ndarray, gold: np.ndarray) -> tuple[float, float]:
    tp = (pred & gold).sum()
    return (tp / pred.sum() if pred.sum() else np.nan, tp / gold.sum() if gold.sum() else np.nan)


def boot_prf(pred: np.ndarray, gold: np.ndarray, n: int = 2000, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    p, r = prf(pred, gold)
    ps, rs = [], []
    for _ in range(n):
        ix = rng.integers(0, len(gold), len(gold))
        a, b = prf(pred[ix], gold[ix])
        ps.append(a)
        rs.append(b)
    q = lambda x: [float(np.nanquantile(x, 0.025)), float(np.nanquantile(x, 0.975))]  # noqa: E731
    return {"precision": float(p), "precision_ci": q(ps), "recall": float(r), "recall_ci": q(rs)}


def systems(train: pl.DataFrame, rows: pl.DataFrame, full: pl.DataFrame) -> dict[str, np.ndarray]:
    """Predictions of every system on `rows`. Fit only on `train`."""
    xt = features(train["publication_number"].to_list(), full)
    xr = features(rows["publication_number"].to_list(), full)
    yt = train["label"].is_in(list(POSITIVE)).to_numpy()
    clf = logreg().fit(vectors(train["publication_number"].to_list()), yt)
    out = {
        "B0_cpv35": np.array([baselines.b0(c) for c in xr["cpv"].to_list()]),
        "B1_keywords": np.array([baselines.b1(t) for t in xr["text"].to_list()]),
        "logreg_bge_m3": clf.predict_proba(vectors(rows["publication_number"].to_list()))[:, 1]
        >= load()["classifier"]["threshold"],
    }
    llm = llm_preds(rows["publication_number"].to_list())
    if all(x is not None for x in llm):
        out["llm_rubric"] = np.array(llm, bool)
    _ = xt
    return out


def scored(df: pl.DataFrame) -> pl.DataFrame:
    n = df.group_by("stratum").agg((pl.col("label") == "cannot_tell").sum().alias("cannot_tell"))
    print("cannot_tell per stratum (A7):", dict(n.iter_rows()))
    return df.filter(pl.col("label") != "cannot_tell")


def dev() -> None:
    full = corpus("full")
    tr = scored(labels("train"))
    y = tr["label"].is_in(list(POSITIVE)).to_numpy()
    x = vectors(tr["publication_number"].to_list())
    cv = StratifiedKFold(5, shuffle=True, random_state=0)
    for c in (0.1, 0.3, 1.0, 3.0, 10.0):
        pred = cross_val_predict(logreg(c), x, y, cv=cv).astype(bool)
        print(f"logreg C={c}: precision {prf(pred, y)[0]:.3f} recall {prf(pred, y)[1]:.3f}")
    xr = features(tr["publication_number"].to_list(), full)
    for name, pred in {
        "B0_cpv35": np.array([baselines.b0(c) for c in xr["cpv"].to_list()]),
        "B1_keywords": np.array([baselines.b1(t) for t in xr["text"].to_list()]),
    }.items():
        print(f"{name}: precision {prf(pred, y)[0]:.3f} recall {prf(pred, y)[1]:.3f}")


def git_sha() -> str:
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip()


def test() -> None:
    full = corpus("full")
    tr, te = scored(labels("train")), scored(labels("test"))
    gold = te["label"].is_in(list(POSITIVE)).to_numpy()
    cfg = load()
    rows = []
    for name, pred in systems(tr, te, full).items():
        m = boot_prf(pred, gold)
        rows.append(
            {
                "run_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "commit": git_sha(),
                "system": name,
                "n_test": len(gold),
                **{k: json.dumps(v) if isinstance(v, list) else v for k, v in m.items()},
                "llm_model": cfg["llm"]["bulk_model"] if name == "llm_rubric" else "",
            }
        )
        print(name, m)
    df = pl.DataFrame(rows)
    if RESULTS.exists():
        df = pl.concat([pl.read_csv(RESULTS, infer_schema_length=0), df.cast(pl.String)])
    df.write_csv(RESULTS)


def estimate(
    n_pos: dict, n_pos_out: dict, test: dict, bootstrap: int = 2000, seed: int = 0
) -> dict:
    """Stratified precision-corrected share.

    n_pos[s]:     classifier-positive count in the population of stratum s
    n_pos_out[s]: of those, how many are 'outside' for this measure
    test[s]:      boolean array, gold relevance of test items predicted positive in s
    """
    test = {s: np.asarray(v, bool) for s, v in test.items()}
    merged = {}
    for s in list(test):
        if s in test and len(test[s]) < MIN_STRATUM and len(test) > 1:
            t = NEIGHBOUR[s] if NEIGHBOUR[s] in test else next(k for k in test if k != s)
            test[t] = np.concatenate([test[t], test.pop(s)])
            merged[s] = t
    prec_of = lambda tt, s: tt[merged.get(s, s)].mean()  # noqa: E731

    def share(tt: dict) -> float:
        num = sum(n_pos_out[s] * prec_of(tt, s) for s in n_pos)
        den = sum(n_pos[s] * prec_of(tt, s) for s in n_pos)
        return num / den

    point = share(test)
    rng = np.random.default_rng(seed)
    boots = [
        share({s: v[rng.integers(0, len(v), len(v))] for s, v in test.items()})
        for _ in range(bootstrap)
    ]
    return {
        "share": float(point),
        "ci95": [float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))],
        "merged": merged,
        "precision": {s: float(v.mean()) for s, v in test.items()},
    }


def ppi(pop: pl.DataFrame, te: pl.DataFrame, pred_te: np.ndarray, n: int = 4000) -> dict:
    """Prediction-powered inference (Angelopoulos et al., 2023) for the share (added
    2026-12-10). Per stratum, the relevant rate (and the relevant-and-outside rate) is the
    classifier's mean prediction over the whole stratum plus the mean error on the hand-labelled
    test notices of that stratum, so classifier bias is corrected by the labels while the
    predictions supply the population detail. The classifier was fit on train labels only.
    Interval: stratified bootstrap over the test labels (the population term is exact)."""
    gold = te["label"].is_in(list(POSITIVE)).to_numpy().astype(float)
    f_te = pred_te.astype(float)
    st = te["stratum"].to_numpy()
    lab = te.join(
        pop.select("publication_number", "outside_35", "outside_all"),
        on="publication_number",
        how="left",
    )
    out_te = {k: lab[k].fill_null(True).to_numpy() for k in ("outside_35", "outside_all")}
    sizes = dict(pop.group_by("stratum").len().iter_rows())
    res = {}
    for key in ("outside_35", "outside_all"):
        mean_f = {}
        for s in sizes:
            x = pop.filter(pl.col("stratum") == s)
            f = x["pred"].cast(float).to_numpy()
            o = x[key].to_numpy()
            mean_f[s] = (f.mean(), (f * o).mean())
        idx = {s: np.where(st == s)[0] for s in sizes}

        def share(pick, mean_f=mean_f, key=key):
            num = den = 0.0
            for s, i in pick.items():
                e = gold[i] - f_te[i]
                rel = mean_f[s][0] + e.mean()
                rel_out = mean_f[s][1] + (e * out_te[key][i]).mean()
                num += sizes[s] * rel_out
                den += sizes[s] * rel
            return num / den

        rng = np.random.default_rng(0)
        boots = [
            share({s: i[rng.integers(0, len(i), len(i))] for s, i in idx.items()}) for _ in range(n)
        ]
        res[key] = {
            "share": float(share(idx)),
            "ci95": [float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))],
        }
    return res


def by_value(pos: pl.DataFrame, h: dict, cfg: dict) -> dict:
    """Share by awarded value instead of count (added 2026-11-29). Result notices with a EUR
    total at or under the A17 cap, one per procedure, weighted by each stratum's count
    precision (assumes precision does not depend on value)."""
    cap = float(cfg["analytics"]["value_cap_eur"])
    r = pos.filter(
        (pl.col("form_type") == "result")
        & pl.col("total_value").is_not_null()
        & (pl.col("total_value_cur").list.first() == "EUR")
        & (pl.col("total_value") <= cap)
    )
    r = r.with_columns(key=pl.coalesce("procedure_id", "publication_number")).unique(
        "key", keep="first"
    )
    results = pos.filter(pl.col("form_type") == "result").height
    prec = {s: h["precision"][h["merged"].get(s, s)] for s in ("seed_inside", "seed_outside")}
    prec["expansion"] = (
        prec["seed_outside"] if "expansion" in h["merged"] else h["precision"]["expansion"]
    )
    v = dict(r.group_by("stratum").agg(pl.col("total_value").sum()).iter_rows())
    w = {s: v.get(s, 0.0) * prec[s] for s in prec}
    return {
        "share": sum(w[s] for s in ("seed_outside", "expansion")) / sum(w.values()),
        "value_eur_bn": {s: round(x / 1e9, 2) for s, x in v.items()},
        "result_notices": results,
        "with_eur_value": r.height,
        "coverage": r.height / max(results, 1),
    }


def label_only(sizes: dict, pop: pl.DataFrame, cfg: dict, n: int = 2000) -> dict:
    """Share estimated from the hand labels alone, no classifier (design-based).

    Each stratum's sample is random, so its labelled-relevant rate estimates the stratum's
    relevant rate. Share = sum over strata N_s * mean(relevant and outside) / sum N_s *
    mean(relevant). Stratified bootstrap over labelled notices.
    """
    lab = pl.concat([scored(labels("train")), scored(labels("test"))]).join(
        pop.select("publication_number", "outside_35", "outside_all"), on="publication_number"
    )
    rng = np.random.default_rng(0)
    out = {}
    for name, split, pos_set in [
        ("all_600", None, POSITIVE),
        ("train", "train", POSITIVE),
        ("test", "test", POSITIVE),
        ("all_600_core_only", None, {"defence_core"}),
    ]:
        d = lab if split is None else lab.filter(pl.col("split") == split)
        by = {}
        for s in sizes:
            x = d.filter(pl.col("stratum") == s)
            rel = x["label"].is_in(list(pos_set)).to_numpy()
            by[s] = (rel, x["outside_35"].to_numpy(), x["outside_all"].to_numpy())

        def share(b, k):
            num = sum(sizes[s] * (r & o[k]).mean() for s, (r, *o) in b.items() if len(r))
            den = sum(sizes[s] * r.mean() for s, (r, *_) in b.items() if len(r))
            return num / den

        res = {}
        for k, key in ((0, "outside_35"), (1, "outside_all")):
            boots = []
            for _ in range(n):
                bb = {}
                for s, (r, a, c) in by.items():
                    i = rng.integers(0, len(r), len(r))
                    bb[s] = (r[i], a[i], c[i])
                boots.append(share(bb, k))
            res[key] = {
                "share": float(share(by, k)),
                "ci95": [float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))],
            }
        res["n"] = d.height
        res["relevant_rate"] = {s: float(r.mean()) for s, (r, *_) in by.items() if len(r)}
        out[name] = res
    return out


def share_cmd(system: str = "logreg_bge_m3") -> None:
    cfg = load()
    # The estimate's population is frozen at the SPEC freeze; later notices feed only the site.
    last = dt.date.fromisoformat(str(cfg["estimate"]["last_day"]))
    full = mark_seed(
        corpus("full").filter(pl.col("publication_date") <= last), cfg["routes"], reviewed()
    )
    exp = set(pl.read_parquet(DATA / "expansion.parquet")["publication_number"])
    pop = full.filter(pl.col("seed") | pl.col("publication_number").is_in(exp)).with_columns(
        stratum=pl.when(~pl.col("seed"))
        .then(pl.lit("expansion"))
        .when(pl.col("outside_35"))
        .then(pl.lit("seed_outside"))
        .otherwise(pl.lit("seed_inside")),
        outside_all=pl.col("cpv").map_elements(
            lambda c: outside(c, cfg["defence_codes"]), return_dtype=pl.Boolean
        ),
    )
    tr, te = scored(labels("train")), scored(labels("test"))
    pred_pop = systems(tr, pop, full)[system]
    clf = logreg().fit(
        vectors(tr["publication_number"].to_list()), tr["label"].is_in(list(POSITIVE)).to_numpy()
    )
    score_pop = clf.predict_proba(vectors(pop["publication_number"].to_list()))[:, 1]
    pred_te = systems(tr, te, full)[system]
    pop = pop.with_columns(pred=pl.Series(pred_pop), score=pl.Series(score_pop))
    pos = pop.filter("pred")
    n_pos = dict(pos.group_by("stratum").len().iter_rows())
    n_out35 = {s: (n if s != "seed_inside" else 0) for s, n in n_pos.items()}
    n_outall = dict(pos.filter("outside_all").group_by("stratum").len().iter_rows())
    gold = te["label"].is_in(list(POSITIVE)).to_numpy()
    st = te["stratum"].to_numpy()
    test = {s: gold[(st == s) & pred_te] for s in n_pos}
    # SPEC 3 sensitivity: outside by the main code only, and the procedure as the unit
    main_out = ~pos["cpv_main"].list.eval(pl.element().str.starts_with("35")).list.any().fill_null(
        False
    )
    n_outmain = dict(pos.filter(main_out).group_by("stratum").len().iter_rows())
    proc = pos.with_columns(key=pl.coalesce("procedure_id", "publication_number")).unique(
        "key", keep="first"
    )
    n_pos_p = dict(proc.group_by("stratum").len().iter_rows())
    n_out_p = {s: (n if s != "seed_inside" else 0) for s, n in n_pos_p.items()}
    core = te["label"].eq("defence_core").to_numpy()
    test_core = {s: core[(st == s) & pred_te] for s in n_pos}
    sizes = dict(pop.group_by("stratum").len().iter_rows())
    h = estimate(n_pos, n_out35, test)
    prec = lambda s: h["precision"][h["merged"].get(s, s)]  # noqa: E731
    hidden = {s: n_pos[s] * prec(s) for s in n_pos if s != "seed_inside"}
    res = {
        "system": system,
        "H": h,
        "H_all": estimate(n_pos, {s: n_outall.get(s, 0) for s in n_pos}, test),
        "H_core": estimate(n_pos, n_out35, test_core),
        "H_main_code": estimate(n_pos, {s: n_outmain.get(s, 0) for s in n_pos}, test),
        "H_per_procedure": estimate(n_pos_p, n_out_p, test),
        "stratum_sizes": sizes,
        "n_pos_per_procedure": n_pos_p,
        "hidden_estimated": {s: round(v) for s, v in hidden.items()},
        "expansion_share_of_hidden": hidden.get("expansion", 0) / sum(hidden.values()),
        "label_only": label_only(sizes, pop, cfg),
        "by_value": by_value(pos, h, cfg),
        "ppi": ppi(pop, te, pred_te),
        "n_pos": n_pos,
        "recall_by_stratum": {
            s: float(pred_te[(st == s) & gold].mean()) if ((st == s) & gold).any() else None
            for s in n_pos
        },
    }
    (ROOT / "eval/hidden_demand.json").write_text(json.dumps(res, indent=1) + "\n")
    pos.select("publication_number", "score", "stratum").write_parquet(DATA / "positives.parquet")
    print(json.dumps(res, indent=1))


def caps_cmd() -> None:
    """Capability micro-F1 (SPEC 5) on test notices labelled core or dual, 12 classes."""
    full = corpus("full")
    te = scored(labels("test")).filter(pl.col("label").is_in(list(POSITIVE)))
    ids = te["publication_number"].to_list()
    gold = [set(c) for c in te["caps"].to_list()]
    x = features(ids, full)
    preds = {"B_keywords": [set(baselines.capabilities(t)) for t in x["text"].to_list()]}
    d = DATA / "llm/tags" / load()["llm"]["bulk_model"]
    got = [d / f"{p}.json" for p in ids]
    if all(f.exists() for f in got):
        preds["llm_tags"] = [
            set((json.loads(f.read_text())["result"] or {}).get("capabilities", [])) for f in got
        ]

    def micro(pr: list[set], gd: list[set]) -> float:
        tp = sum(len(a & b) for a, b in zip(pr, gd, strict=True))
        fp = sum(len(a - b) for a, b in zip(pr, gd, strict=True))
        fn = sum(len(b - a) for a, b in zip(pr, gd, strict=True))
        return 2 * tp / (2 * tp + fp + fn) if tp else 0.0

    rng = np.random.default_rng(0)
    res = {"n": len(ids)}
    for name, pr in preds.items():
        boots = []
        for _ in range(2000):
            ix = rng.integers(0, len(ids), len(ids))
            boots.append(micro([pr[i] for i in ix], [gold[i] for i in ix]))
        res[name] = {
            "micro_f1": micro(pr, gold),
            "ci95": [float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))],
        }
    (ROOT / "eval/capabilities.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))


def seed_baseline() -> None:
    """B2: "the notice is in the seed" as a classifier. A rule, no fitting; added 2026-11-29
    after the test set was scored, as the honest baseline for what the embedding adds."""
    te = scored(labels("test"))
    gold = te["label"].is_in(list(POSITIVE)).to_numpy()
    pred = (te["stratum"] != "expansion").to_numpy()
    m = boot_prf(pred, gold)
    row = {
        "run_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "commit": git_sha(),
        "system": "B2_in_seed",
        "n_test": len(gold),
        **{k: json.dumps(v) if isinstance(v, list) else v for k, v in m.items()},
        "llm_model": "",
    }
    df = pl.read_csv(RESULTS, infer_schema_length=0).filter(pl.col("system") != "B2_in_seed")
    pl.concat([df, pl.DataFrame([row]).cast(pl.String)]).write_csv(RESULTS)
    print(m)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["dev", "test", "share", "caps", "seed-baseline"])
    ap.add_argument("--system", default="logreg_bge_m3")
    a = ap.parse_args()
    if a.step == "share":
        share_cmd(a.system)
    elif a.step == "caps":
        caps_cmd()
    else:
        {"dev": dev, "test": test, "seed-baseline": seed_baseline}[a.step]()
