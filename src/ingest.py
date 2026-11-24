"""Collect notices into one Parquet file per month (pool) or per day (full)."""

import argparse
import datetime as dt
import json
from collections.abc import Iterator
from pathlib import Path

import polars as pl

from src.config import DATA, load, pool_query
from src.models import Notice, parse
from src.ted import Client

DAY = dt.timedelta(days=1)


def month_windows(start: dt.date, end: dt.date) -> Iterator[tuple[dt.date, dt.date]]:
    while start <= end:
        nxt = (start.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
        yield start, min(nxt - DAY, end)
        start = nxt


def day_windows(start: dt.date, end: dt.date) -> Iterator[tuple[dt.date, dt.date]]:
    while start <= end:
        yield start, start
        start += DAY


def polars_schema() -> dict:
    kinds = {
        "publication_date": pl.Date,
        "dispatch_date": pl.Date,
        "ingested_at": pl.Datetime("us", "UTC"),
        "outside_35": pl.Boolean,
        "total_value": pl.Float64,
        "estimated_value": pl.Float64,
    }
    return {
        name: kinds.get(name, pl.List(pl.String) if f.annotation == list[str] else pl.String)
        for name, f in Notice.model_fields.items()
    }


def write(path: Path, notices: list[Notice]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df = pl.DataFrame([n.model_dump() for n in notices], schema=polars_schema(), orient="row")
    tmp = path.with_suffix(".tmp")
    df.sort("publication_number").write_parquet(tmp, compression="zstd")
    tmp.replace(path)


def keep_first_ingest(path: Path, notices: list[Notice]) -> None:
    """A re-fetch must not move ingested_at, or the freshness metric would be meaningless."""
    if not path.exists():
        return
    old = pl.read_parquet(path, columns=["publication_number", "ingested_at"])
    seen = dict(old.iter_rows())
    for n in notices:
        n.ingested_at = seen.get(n.publication_number, n.ingested_at)


def log(event: dict) -> None:
    DATA.mkdir(exist_ok=True)
    with (DATA / "runs.jsonl").open("a") as f:
        f.write(json.dumps(event, default=str) + "\n")


def run(scope: str, daily: bool, client: Client, cfg: dict, today: dt.date) -> int:
    end = today - DAY  # the current day may still be filling up
    start = cfg["scope"]["start"]
    if daily:
        start = max(start, today - cfg["ted"]["refetch_days"] * DAY)
        end = today
    where = pool_query(cfg["routes"]) if scope == "pool" else None
    # Daily files never share a name with the backfill's, so neither can overwrite the other.
    if daily or scope == "full":
        windows, kind = day_windows(start, end), "day"
    else:
        windows, kind = month_windows(start, end), "month"
    total = 0
    for a, b in windows:
        path = DATA / "ted" / scope / kind / f"{a:%Y-%m-%d}_{b:%Y-%m-%d}.parquet"
        if path.exists() and not daily:
            continue
        now = dt.datetime.now(dt.UTC)
        notices = [parse(r, cfg["routes"], now) for r in client.window(a, b, where)]
        older = [f for f in path.parent.glob(f"{a:%Y-%m-%d}_*.parquet") if f != path]
        for f in [path, *older]:
            keep_first_ingest(f, notices)
        write(path, notices)
        for f in older:  # a still-open month, now superseded by a longer window
            f.unlink()
        total += len(notices)
        log({"at": now, "scope": scope, "daily": daily, "from": a, "to": b, "n": len(notices)})
        print(f"{a} .. {b}  {len(notices):>6}", flush=True)
    return total


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scope", choices=["pool", "full"], default="pool")
    ap.add_argument("--daily", action="store_true")
    args = ap.parse_args()
    cfg = load()
    n = run(args.scope, args.daily, Client(cfg["ted"]), cfg, dt.datetime.now(dt.UTC).date())
    print(f"{n} notices fetched")


if __name__ == "__main__":
    main()
