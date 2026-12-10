"""Freshness (A15) and reliability, one row per daily run appended to eval/daily_runs.csv.

Fresh = first ingested_at within `freshness.hours` of 12:00 Europe/Brussels on the
publication date. Only publication dates on or after the first daily run count, because
backfilled notices were never meant to be fresh.
"""

import csv
import datetime as dt
from zoneinfo import ZoneInfo

import duckdb

from src.config import DATA, ROOT, load

LOG = ROOT / "eval/daily_runs.csv"


def measure(first_run: dt.date, cfg: dict) -> dict:
    f = cfg["freshness"]
    hh, mm = map(int, f["reference"].split(":"))
    tz = ZoneInfo(f["tz"])
    rows = duckdb.sql(
        f"""select publication_number, any_value(publication_date), min(ingested_at)
            from read_parquet('{DATA}/ted/pool/day/*.parquet')
            where publication_date >= '{first_run}' group by 1"""
    ).fetchall()
    fresh = 0
    for _, pub, ing in rows:
        ref = dt.datetime.combine(pub, dt.time(hh, mm), tz)
        fresh += (ing - ref).total_seconds() <= f["hours"] * 3600
    return {"notices": len(rows), "fresh": fresh, "share": fresh / len(rows) if rows else None}


def main() -> None:
    cfg = load()
    runs = list(csv.DictReader(LOG.open())) if LOG.exists() else []
    # The run date is the Brussels calendar day. The workflow is scheduled several times a day
    # because GitHub delays or drops scheduled runs; only the first success of a day is logged.
    today = dt.datetime.now(ZoneInfo(cfg["freshness"]["tz"])).date()
    if any(r["run_date"] == today.isoformat() for r in runs):
        print(f"{today} already logged; nothing to add")
        return
    first = dt.date.fromisoformat(runs[0]["run_date"]) if runs else today
    m = measure(first, cfg)
    row = {"run_date": today.isoformat(), "status": "ok", **m}
    new = not LOG.exists()
    with LOG.open("a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)
    print(row)


if __name__ == "__main__":
    main()
