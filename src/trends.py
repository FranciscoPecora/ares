"""Trends, events and forecasts (A24). Exploratory: no target, no claim of cause.

Counts new procurements (config trends.forms) among flagged defence-relevant notices, per month,
buyer country and sector (config trends.sectors), and:
  growth     last 12 complete months against the 12 before, per sector, country and both
  events     each event in eval/events.yaml (frozen before any number here): change in the
             expected sectors and countries after the event, net of a control series, with a
             placebo p-value from the same statistic at every other feasible month
  forecast   next months per sector and country; the model is kept only where it beats the
             seasonal naive forecast in a rolling backtest

  python -m src.trends      -> eval/trends.json, docs/TRENDS.md, site/trends.json
"""

import json
import math
import re
from datetime import date

import duckdb
import numpy as np
import polars as pl
import yaml
from sklearn.linear_model import PoissonRegressor

from src.config import DATA, ROOT, load

FULL = str(DATA / "ted/full/day/*.parquet")


def months(cfg: dict) -> list[str]:
    y, m = map(int, cfg["first_month"].split("-"))
    out = []
    while f"{y:04d}-{m:02d}" <= cfg["last_month"]:
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def add_months(ym: str, k: int) -> str:
    y, m = map(int, ym.split("-"))
    t = y * 12 + m - 1 + k
    return f"{t // 12:04d}-{t % 12 + 1:02d}"


def kw_regex(terms: list[str]) -> str:
    parts = [re.escape(t[:-1]) + r"\w*" if t.endswith("*") else re.escape(t) for t in terms]
    return r"(?i)(?:^|[^\w])(?:" + "|".join(parts) + r")(?:$|[^\w])"


def sector_of(cpvs: list[str], title: str, sectors: dict) -> list[str]:
    """Pure rule, used by load() through polars and directly by tests."""
    out = []
    for name, rule in sectors.items():
        hit = any(c.startswith(tuple(rule["cpv"])) for c in cpvs) and not (
            rule.get("not_cpv")
            and all(
                c.startswith(tuple(rule["not_cpv"]))
                for c in cpvs
                if c.startswith(tuple(rule["cpv"]))
            )
        )
        if not hit and rule.get("kw"):
            hit = re.search(kw_regex(rule["kw"]), title or "") is not None
        if hit:
            out.append(name)
    return out


def notices(cfg: dict) -> pl.DataFrame:
    """One row per flagged new-procurement notice: id, month, country, cpv, title, buyer,
    sectors, and `core` (bought by a defence or security buyer)."""
    forms = ", ".join(f"'{f}'" for f in cfg["forms"])
    pos = [str(f) for f in sorted(DATA.glob("positives*.parquet"))]  # frozen + post-freeze
    df = (
        duckdb.sql(
            f"""select n.publication_number id, strftime(n.publication_date, '%Y-%m') as "month",
                   n.buyer_countries[1] country, n.cpv, coalesce(n.title, '') || ' ' ||
                   coalesce(n.title_en, '') title, n.buyer_names[1] buyer, n.procedure_id,
                   n.buyer_names, n.buyer_countries, n.routes, n.main_activities
            from read_parquet('{FULL}', union_by_name=true) n
            join read_parquet({pos}) p using (publication_number)
            where n.form_type in ({forms})
            -- one row per procedure: re-published calls of the same procedure count once
            qualify row_number() over (partition by coalesce(n.procedure_id, n.publication_number)
                                       order by n.publication_date, n.publication_number) = 1"""
        )
        .pl()
        .drop("procedure_id")
    )
    df = df.filter(
        pl.col("month").is_between(pl.lit(cfg["first_month"]), pl.lit(cfg["last_month"]))
    )
    sec = cfg["sectors"]
    df = df.with_columns(
        sector=pl.struct("cpv", "title").map_elements(
            lambda r: sector_of(r["cpv"] or [], r["title"], sec), return_dtype=pl.List(pl.String)
        )
    )
    # core: bought by a defence or security buyer. A defence CPV code is not enough: the only
    # CPV code for drones (35613000) sits in the defence division and civil buyers use it.
    from src import buyers
    from src.gold import mark_seed

    df = mark_seed(df, {"directive": {"seed": True}}, buyers.reviewed())
    act = df["main_activities"].list.eval(pl.element().is_in(["defence", "pub-os"])).list.any()
    df = df.with_columns(core=pl.col("seed") | act.fill_null(False))
    return df.drop("buyer_names", "buyer_countries", "routes", "main_activities", "seed")


def ted_totals(cfg: dict) -> dict[str, int]:
    """All TED new procurements per month, defence or not: the denominator for shares."""
    forms = ", ".join(f"'{f}'" for f in cfg["forms"])
    rows = duckdb.sql(
        f"""select strftime(publication_date, '%Y-%m') m, count(*) from
            read_parquet('{FULL}', union_by_name=true) where form_type in ({forms}) group by 1"""
    ).fetchall()
    return {m: n for m, n in rows if cfg["first_month"] <= m <= cfg["last_month"]}


def counts(df: pl.DataFrame, ms: list[str], sector: str | None, countries) -> np.ndarray:
    """Monthly counts for a sector ('all' or None = any) and a set of countries (or 'all')."""
    d = df
    if sector and sector != "all":
        d = d.filter(pl.col("sector").list.contains(sector))
    if countries != "all":
        d = d.filter(pl.col("country").is_in(list(countries)))
    got = dict(d.group_by("month").len().iter_rows())
    return np.array([got.get(m, 0) for m in ms], dtype=float)


def rate_ratio(a: float, b: float) -> dict:
    """a (recent) over b (earlier) with a 95% interval on the log scale (Poisson counts)."""
    r = (a + 0.5) / (b + 0.5)
    se = math.sqrt(1 / (a + 0.5) + 1 / (b + 0.5))
    return {
        "recent": int(a),
        "earlier": int(b),
        "change": r - 1,
        "ci95": [r * math.exp(-1.96 * se) - 1, r * math.exp(1.96 * se) - 1],
    }


# ---------- growth ----------


def growth(df: pl.DataFrame, ms: list[str], tot: dict, cfg: dict) -> dict:
    recent, earlier = ms[-12:], ms[-24:-12]
    t_r = sum(tot[m] for m in recent)
    t_e = sum(tot[m] for m in earlier)
    ex = df.explode("sector")
    out = {
        "recent": [recent[0], recent[-1]],
        "earlier": [earlier[0], earlier[-1]],
        "ted_change": t_r / t_e - 1,
    }

    def table(keys: list[str], d: pl.DataFrame) -> list[dict]:
        g = (
            d.with_columns(
                per=pl.when(pl.col("month").is_in(recent))
                .then(pl.lit("r"))
                .when(pl.col("month").is_in(earlier))
                .then(pl.lit("e"))
            )
            .filter(pl.col("per").is_not_null())
            .group_by([*keys, "per"])
            .len()
            .pivot(on="per", index=keys, values="len")
            .fill_null(0)
        )
        for c in ("r", "e"):
            if c not in g.columns:
                g = g.with_columns(pl.lit(0).alias(c))
        rows = []
        for row in g.iter_rows(named=True):
            if max(row["r"], row["e"]) < cfg["min_count"]:
                continue
            rr = rate_ratio(row["r"], row["e"])
            # change in share of all TED new procurements: removes TED-wide volume swings
            rr["share_change"] = (row["r"] / t_r) / max(row["e"] / t_e, 1e-9) - 1
            rows.append({**{k: row[k] for k in keys}, **rr})
        return sorted(rows, key=lambda x: -x["change"])

    out["total"] = rate_ratio(
        df.filter(pl.col("month").is_in(recent)).height,
        df.filter(pl.col("month").is_in(earlier)).height,
    )
    out["sector"] = table(["sector"], ex.filter(pl.col("sector").is_not_null()))
    out["country"] = table(["country"], df)
    cs = table(["country", "sector"], ex.filter(pl.col("sector").is_not_null()))
    out["country_sector"] = cs

    # who drove the biggest risers: buyers adding the most notices
    drivers = []
    risers = [x for x in cs if x["ci95"][0] > 0][:8]
    for x in risers:
        d = ex.filter((pl.col("country") == x["country"]) & (pl.col("sector") == x["sector"]))
        b = (
            d.with_columns(
                r=pl.col("month").is_in(recent).cast(int),
                e=pl.col("month").is_in(earlier).cast(int),
            )
            .group_by("buyer")
            .agg(pl.col("r").sum(), pl.col("e").sum())
            .with_columns(add=pl.col("r") - pl.col("e"))
            .sort("add", descending=True)
            .head(3)
        )
        drivers.append(
            {
                "country": x["country"],
                "sector": x["sector"],
                "buyers": [
                    {"buyer": r["buyer"], "recent": r["r"], "earlier": r["e"]}
                    for r in b.iter_rows(named=True)
                    if r["add"] > 0
                ],
            }
        )
    out["drivers"] = drivers
    return out


# ---------- events ----------


def did(y: np.ndarray, c: np.ndarray, i: int, pre: int, w: tuple[int, int]) -> tuple:
    """Log change after vs before month index i, treated minus control."""
    a, b = i + w[0], i + w[1] + 1
    t = math.log((y[a:b].mean() + 0.5) / (y[i - pre : i].mean() + 0.5))
    k = math.log((c[a:b].mean() + 0.5) / (c[i - pre : i].mean() + 0.5))
    return t, k, t - k


def events(df: pl.DataFrame, ms: list[str], tot: dict, cfg: dict) -> list[dict]:
    spec = yaml.safe_load((ROOT / "eval/events.yaml").read_text())["events"]
    all_ted = np.array([tot[m] for m in ms], dtype=float)
    every = sorted({c for c in df["country"].drop_nulls().to_list()})
    out = []
    for e in spec:
        d = e["date"] if isinstance(e["date"], date) else date.fromisoformat(str(e["date"]))
        em = f"{d.year:04d}-{d.month:02d}"
        i = ms.index(em)
        w = tuple(e["window"])
        pre = min(cfg["pre_months"], i)  # an event early in the data gets a shorter "before"
        for s in e["sectors"]:
            y = counts(df, ms, s, e["countries"])
            if e["countries"] == "all":
                # pan-European event: compare with all TED new procurements, defence or not
                c, control = all_ted - (counts(df, ms, None, "all")), "all non-defence TED"
            else:
                others = [x for x in every if x not in e["countries"]]
                c, control = counts(df, ms, s, others), "same sector, other countries"
            row = {
                "id": e["id"],
                "date": str(d),
                "what": e["what"],
                "source": e["source"],
                "sector": s,
                "countries": e["countries"],
                "window": list(w),
                "control": control,
                "before_months": pre,
                "before_per_month": float(y[i - pre : i].mean()),
            }
            last = i + w[1]
            if last >= len(ms):
                avail = ms[i + w[0] : len(ms)]
                row["status"] = "too early"
                row["after_months_available"] = len(avail)
                if avail:
                    row["after_per_month_so_far"] = float(y[i + w[0] :].mean())
                out.append(row)
                continue
            t, k, eff = did(y, c, i, pre, w)
            # placebo: the same statistic at every other month with full windows
            pl_ = [did(y, c, j, pre, w)[2] for j in range(pre, len(ms) - w[1]) if j != i]
            p = (1 + sum(x >= eff for x in pl_)) / (1 + len(pl_))
            row.update(
                status="measured",
                after_per_month=float(y[i + w[0] : last + 1].mean()),
                raw_change=math.exp(t) - 1,
                control_change=math.exp(k) - 1,
                net_change=math.exp(eff) - 1,
                placebo_p=p,
                placebo_n=len(pl_),
                min_p=1 / (1 + len(pl_)),
            )
            out.append(row)
    return out


# ---------- forecast ----------


def features(n: int, start_month: int) -> np.ndarray:
    t = np.arange(n)
    moy = (start_month - 1 + t) % 12
    X = np.zeros((n, 12))
    X[:, 0] = t / 12
    for k in range(1, 12):
        X[:, k] = moy == k
    return X


def predict(y: np.ndarray, h: int, model: str, start_month: int) -> np.ndarray:
    n = len(y)
    if model == "seasonal_naive":
        return np.array([y[n - 12 + (j % 12)] for j in range(h)])
    if model == "mean12":
        return np.full(h, y[-12:].mean())
    X = features(n + h, start_month)
    m = PoissonRegressor(alpha=1e-4, max_iter=1000).fit(X[:n], y)
    return m.predict(X[n:])


MODELS = ["seasonal_naive", "mean12", "poisson_trend_season"]


def forecast_one(y: np.ndarray, ms: list[str], cfg: dict) -> dict:
    h, k = cfg["horizon"], cfg["backtest_origins"]
    sm = int(ms[0][5:])
    errs = {m: [] for m in MODELS}
    for o in range(len(y) - h - k + 1, len(y) - h + 1):
        for m in MODELS:
            errs[m].extend(
                np.abs(predict(y[:o], h, m, sm) - y[o : o + h]) / np.maximum(y[o : o + h], 1)
            )
    mape = {m: float(np.mean(v)) for m, v in errs.items()}
    best = min(MODELS, key=lambda m: mape[m])
    f = predict(y, h, best, sm)
    q = float(np.quantile(errs[best], 0.8))
    fut = [add_months(ms[-1], j + 1) for j in range(h)]
    same_last_year = y[-12 : -12 + h].sum()
    growth_yr = 0.0  # seasonal naive and the 12-month mean predict no growth by construction
    if best == "poisson_trend_season":
        X = features(len(y), sm)
        growth_yr = math.exp(PoissonRegressor(alpha=1e-4, max_iter=1000).fit(X, y).coef_[0]) - 1
    return {
        "growth_per_year": float(growth_yr),
        "model": best,
        "backtest_mape": mape,
        "skill_vs_naive": 1 - mape[best] / mape["seasonal_naive"]
        if mape["seasonal_naive"]
        else 0.0,
        "months": fut,
        "mean": [float(x) for x in f],
        "lo80": [float(max(x * (1 - q), 0)) for x in f],
        "hi80": [float(x * (1 + q)) for x in f],
        "change_vs_last_year": float(f.sum() / max(same_last_year, 1) - 1),
    }


def forecasts(df: pl.DataFrame, ms: list[str], cfg: dict) -> dict:
    out = {"all": forecast_one(counts(df, ms, None, "all"), ms, cfg)}
    out["sector"] = {s: forecast_one(counts(df, ms, s, "all"), ms, cfg) for s in cfg["sectors"]}
    top = df.group_by("country").len().sort("len", descending=True).head(10)["country"].to_list()
    out["country"] = {c: forecast_one(counts(df, ms, None, [c]), ms, cfg) for c in top}
    return out


# ---------- report ----------


def pc(x: float) -> str:
    return f"{100 * x:+.0f}%"


def markdown(r: dict) -> str:
    g = r["growth"]
    L = [
        "# Trends, events and forecasts (A24)",
        "",
        "Exploratory, added after the main results (see SPEC.md A24). Generated by "
        "`python -m src.trends`; do not edit by hand.",
        "",
        f"New procurements (tender calls and direct awards), {r['months'][0]} to "
        f"{r['months'][-1]}, in the **defence core**: notices the classifier flags as "
        "defence-relevant whose buyer declares defence or public order and safety as its main "
        "activity, or that fall under the defence directive, or that come from a defence buyer "
        f"reviewed by hand ({r['n']:,} notices). The wider set of all "
        f"flagged notices ({r['flagged']['n']:,}) is shown alongside as *all flagged*.",
        "",
        "Why two sets: in the first run, on all flagged notices only, the strongest event link "
        "(Polish drone notices up 475% after the September 2025 incursion) turned out to be "
        "Polish agricultural schools buying tractors and crop drones under a recovery-fund "
        "programme. They carry CPV 35613000, the only CPV code for drones, which sits in the "
        "defence division, so the classifier flags them. The core set, defined by who buys "
        "rather than by code, was added after seeing that "
        "(disclosed in SPEC.md A24). The core is narrower but far cleaner; the flagged set "
        "(test precision 0.53) is broader but noisy.",
        "",
        "Sectors come from CPV codes and a few title terms (config.yaml, trends.sectors); a "
        "notice can be in several.",
        "",
        "## What grew",
        "",
        f"Last 12 months ({g['recent'][0]} to {g['recent'][1]}) against the 12 before. "
        f"All core new procurements: {pc(g['total']['change'])} "
        f"({g['total']['earlier']:,} to {g['total']['recent']:,}). All TED new procurements, "
        f"defence or not: {pc(g['ted_change'])}. *Share* is the change in the sector's share of "
        "all TED new procurements, which removes TED-wide swings.",
        "",
        "| Sector | Before | Last 12 m | Change | 95% interval | Share | All flagged: change |",
        "|---|---:|---:|---:|---|---:|---:|",
    ]
    fl = {x["sector"]: x for x in r["flagged"]["growth"]["sector"]}
    for x in g["sector"]:
        f_ = fl.get(x["sector"])
        L.append(
            f"| {x['sector']} | {x['earlier']:,} | {x['recent']:,} | {pc(x['change'])} | "
            f"{pc(x['ci95'][0])} to {pc(x['ci95'][1])} | {pc(x['share_change'])} | "
            f"{pc(f_['change']) if f_ else ''} |"
        )
    L += [
        "",
        "| Country | Before | Last 12 m | Change | 95% interval |",
        "|---|---:|---:|---:|---|",
    ]
    for x in g["country"]:
        L.append(
            f"| {x['country']} | {x['earlier']:,} | {x['recent']:,} | {pc(x['change'])} | "
            f"{pc(x['ci95'][0])} to {pc(x['ci95'][1])} |"
        )
    L += [
        "",
        "Fastest-rising country and sector pairs (at least "
        f"{r['config']['min_count']} notices in one of the two years, interval above zero):",
        "",
        "| Country | Sector | Before | Last 12 m | Change | Biggest added buyers |",
        "|---|---|---:|---:|---:|---|",
    ]
    drv = {(d["country"], d["sector"]): d["buyers"] for d in g["drivers"]}
    for x in [x for x in g["country_sector"] if x["ci95"][0] > 0][:8]:
        b = "; ".join(
            f"{y['buyer']} ({y['earlier']}→{y['recent']})"
            for y in drv.get((x["country"], x["sector"]), [])
        )
        L.append(
            f"| {x['country']} | {x['sector']} | {x['earlier']} | {x['recent']} | "
            f"{pc(x['change'])} | {b} |"
        )
    cells = g["sector"] + g["country"] + g["country_sector"]
    clear = sum(1 for x in cells if x["ci95"][0] > 0 or x["ci95"][1] < 0)
    L += [
        "",
        f"Of {len(cells)} intervals in these tables, {clear} exclude zero; with no "
        f"correction for multiple comparisons about {round(0.05 * len(cells))} would by "
        "chance alone. Counts are procedures, not money.",
    ]
    fall = [x for x in g["country_sector"] if x["ci95"][1] < 0][-5:]
    if fall:
        L += [
            "",
            "Clearest falls: "
            + "; ".join(f"{x['country']} {x['sector']} {pc(x['change'])}" for x in fall)
            + ".",
        ]

    L += [
        "",
        "## Events",
        "",
        "Events and the sectors and countries each should affect were written in "
        "`eval/events.yaml` and committed before any number here was computed. *Raw* is the "
        "change in monthly new procurements after the event (window, in months after the event "
        "month) against the 12 months before. *Net* subtracts the same change in a control "
        "series. *p* is a placebo test: the share of other months that, treated as fake event "
        "dates, give a net change at least as large. With under three years of data there are "
        "only 10 to 16 placebo months, so p cannot fall below about 0.06 to 0.09: a low p is a "
        "hint, never proof. Tender notices also lag decisions by months to years.",
        "",
        "| Event | Date | Sector | Countries | Window | Before /m | After /m | Raw | Net | p "
        "| All flagged: net, p |",
        "|---|---|---|---|---|---:|---:|---:|---:|---:|---|",
    ]
    fe = {(e["id"], e["sector"]): e for e in r["flagged"]["events"]}
    for e in r["events"]:
        f_ = fe[(e["id"], e["sector"])]
        fx = f"{pc(f_['net_change'])}, {f_['placebo_p']:.2f}" if f_["status"] == "measured" else ""
        cc = "all" if e["countries"] == "all" else ", ".join(e["countries"])
        w = f"+{e['window'][0]}..+{e['window'][1]}"
        if e["status"] == "measured":
            L.append(
                f"| {e['id']} | {e['date']} | {e['sector']} | {cc} | {w} | "
                f"{e['before_per_month']:.1f} | {e['after_per_month']:.1f} | "
                f"{pc(e['raw_change'])} | {pc(e['net_change'])} | {e['placebo_p']:.2f} | {fx} |"
            )
        else:
            so = e.get("after_per_month_so_far")
            L.append(
                f"| {e['id']} | {e['date']} | {e['sector']} | {cc} | {w} | "
                f"{e['before_per_month']:.1f} | "
                f"{'' if so is None else f'{so:.1f}'} | too early "
                f"({e['after_months_available']} of {e['window'][1]} months) | | | |"
            )
    m = [e for e in r["events"] if e["status"] == "measured"]
    hint = [e for e in m if e["placebo_p"] <= 0.1 and e["net_change"] > 0]
    L += [
        "",
        f"{len(m)} event-sector tests measured; {len(hint)} reach the lowest p their "
        "placebo set allows with a positive net change. At this many tests, one or two such "
        "hits are expected by chance alone.",
    ]

    f = r["forecast"]
    L += [
        "",
        "## Forecast",
        "",
        f"Next {r['config']['horizon']} months ({f['all']['months'][0]} to "
        f"{f['all']['months'][-1]}). For each series three models were backtested from "
        f"{r['config']['backtest_origins']} origins: the same month last year (seasonal naive), "
        "the 12-month mean, and a Poisson trend with month-of-year effects. The one with the "
        "lowest backtest error is used; *skill* is its error reduction over seasonal naive "
        "(0 when naive wins). The 80% band comes from backtest errors. *Growth* is the yearly "
        "trend the chosen model implies: only the Poisson model has a trend, so a series where "
        "a flat model forecasts best gets 0 (no growth detectable beyond noise).",
        "",
        "| Series | Model | Skill | Backtest error | Forecast total | 80% band | Growth/yr |",
        "|---|---|---:|---:|---:|---|---:|",
    ]

    def frow(name, x):
        return (
            f"| {name} | {x['model']} | {x['skill_vs_naive']:.2f} | "
            f"{100 * x['backtest_mape'][x['model']]:.0f}% | {sum(x['mean']):,.0f} | "
            f"{sum(x['lo80']):,.0f} to {sum(x['hi80']):,.0f} | "
            f"{pc(x['growth_per_year']) if x['model'] == 'poisson_trend_season' else '0'} |"
        )

    L.append(frow("all core", f["all"]))
    for s, x in sorted(f["sector"].items(), key=lambda kv: -kv[1]["growth_per_year"]):
        L.append(frow(s, x))
    for c, x in sorted(f["country"].items(), key=lambda kv: -kv[1]["growth_per_year"]):
        L.append(frow(c, x))
    L += [
        "",
        "Limits: under three years of history, one structural break (rearmament) inside "
        "it, and counts of notices, not money. Treat forecasts as a baseline to beat, not a "
        "prediction of policy.",
    ]
    return "\n".join(L) + "\n"


def site_series(df: pl.DataFrame, ms: list[str], cfg: dict) -> dict:
    """Monthly series for the site: per sector (all countries) and per top country."""
    top = df.group_by("country").len().sort("len", descending=True).head(12)["country"].to_list()
    return {
        "months": ms,
        "all": counts(df, ms, None, "all").astype(int).tolist(),
        "sector": {s: counts(df, ms, s, "all").astype(int).tolist() for s in cfg["sectors"]},
        "country": {c: counts(df, ms, None, [c]).astype(int).tolist() for c in top},
    }


def main() -> None:
    cfg = load()["trends"]
    ms = months(cfg)
    df = notices(cfg)
    tot = ted_totals(cfg)

    def run(d):
        return {
            "n": d.height,
            "growth": growth(d, ms, tot, cfg),
            "events": events(d, ms, tot, cfg),
            "forecast": forecasts(d, ms, cfg),
        }

    core = df.filter("core")
    r = {
        "config": {k: v for k, v in cfg.items() if k != "sectors"},
        "months": ms,
        **run(core),
        "flagged": run(df),
    }
    (ROOT / "eval/trends.json").write_text(json.dumps(r, indent=1, default=str) + "\n")
    (ROOT / "docs/TRENDS.md").write_text(markdown(r))
    (ROOT / "site").mkdir(exist_ok=True)
    (ROOT / "site/trends.html").write_text((ROOT / "src/trends.html").read_text())
    (ROOT / "site/trends.json").write_text(
        json.dumps(
            {**r, "series": site_series(core, ms, cfg), "series_flagged": site_series(df, ms, cfg)}
        )
    )
    print(f"{core.height:,} core of {df.height:,} flagged -> eval/trends.json, docs/TRENDS.md")


if __name__ == "__main__":
    main()
