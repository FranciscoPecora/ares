import datetime as dt
import json
import re

import httpx
import polars as pl
import pytest

from src import ingest
from src.config import load, match_routes, pool_query
from src.models import number, parse
from src.ted import Client, IncompleteWindow

CFG = load()
NOW = dt.datetime(2026, 11, 24, tzinfo=dt.UTC)
D = dt.date


def raw(n, **kw):
    return {"publication-number": str(n), "publication-date": "2026-09-14+02:00", **kw}


class FakeTed:
    """Serves `per_day` notices for each day. Optionally drops one or fails first."""

    def __init__(self, per_day, cap=10, drop=False, statuses=()):
        self.per_day, self.cap, self.drop = per_day, cap, drop
        self.statuses, self.calls = list(statuses), 0

    def __call__(self, req):
        self.calls += 1
        if self.statuses:
            return httpx.Response(self.statuses.pop(0), text="x")
        b = json.loads(req.content)
        a, z = (
            dt.datetime.strptime(x, "%Y%m%d").date()
            for x in re.findall(r"date[<>]=(\d{8})", b["query"])
        )
        assert b["page"] * b["limit"] <= self.cap + b["limit"]
        days = [a + dt.timedelta(days=i) for i in range((z - a).days + 1)]
        rows = [raw(f"{d}-{i}") for d in days for i in range(self.per_day)]
        s = (b["page"] - 1) * b["limit"]
        chunk = rows[s : s + b["limit"]]
        return httpx.Response(
            200, json={"notices": chunk[1:] if self.drop else chunk, "totalNoticeCount": len(rows)}
        )


def client(fake):
    cfg = {**CFG["ted"], "page_size": 2, "result_cap": 10}
    return Client(cfg, httpx.Client(transport=httpx.MockTransport(fake)), sleep=lambda s: None)


def test_pages_until_complete():
    assert len(list(client(FakeTed(5)).window(D(2026, 9, 1), D(2026, 9, 2), None))) == 10


def test_window_over_cap_is_split_without_loss_or_overlap():
    got = [
        n["publication-number"]
        for n in client(FakeTed(3)).window(D(2026, 9, 1), D(2026, 9, 9), None)
    ]
    assert len(got) == len(set(got)) == 27


def test_single_day_over_cap_raises():
    with pytest.raises(IncompleteWindow):
        list(client(FakeTed(11)).window(D(2026, 9, 1), D(2026, 9, 1), None))


def test_missing_notice_raises():
    with pytest.raises(IncompleteWindow):
        list(client(FakeTed(5, drop=True)).window(D(2026, 9, 1), D(2026, 9, 1), None))


def test_retries_429_but_not_400():
    f = FakeTed(1, statuses=[429, 503])
    assert len(list(client(f).window(D(2026, 9, 1), D(2026, 9, 1), None))) == 1
    f = FakeTed(1, statuses=[400])
    with pytest.raises(RuntimeError):
        list(client(f).window(D(2026, 9, 1), D(2026, 9, 1), None))
    assert f.calls == 1


def test_outside_35_uses_any_code():
    inside = parse(raw(1, **{"classification-cpv": ["18100000", "35811200"]}), CFG["routes"], NOW)
    outside = parse(
        raw(2, **{"classification-cpv": ["50841000"], "legal-basis": ["32009L0081"]}),
        CFG["routes"],
        NOW,
    )
    assert not inside.outside_35 and inside.routes == ["cpv35"]
    assert outside.outside_35 and outside.routes == ["directive", "cpv_extra"]


def test_era_language_and_types():
    n = parse(
        raw(
            1,
            **{
                "notice-subtype": "16",
                "official-language": ["POL"],
                "title-proc": {"eng": "Repair", "pol": "Naprawa"},
            },
        ),
        CFG["routes"],
        NOW,
    )
    assert (n.schema_era, n.title) == ("eforms", "Naprawa")
    assert parse(raw(1), CFG["routes"], NOW).schema_era == "legacy"
    assert number(["1", "2"]) is None and number(888770) == 888770


def test_query_and_local_routes_agree_on_7522_vs_7521():
    assert "classification-cpv=7522*" in pool_query(CFG["routes"])
    assert "classification-cpv=51550000 " in pool_query(CFG["routes"])
    assert match_routes(CFG["routes"], ["75211300"], [], []) == ["cpv_extra"]


def test_month_windows_cover_every_day_once():
    w = list(ingest.month_windows(D(2024, 1, 1), D(2026, 11, 23)))
    assert len(w) == 35 and w[-1] == (D(2026, 11, 1), D(2026, 11, 23))
    assert all(b + dt.timedelta(days=1) == c for (_, b), (c, _) in zip(w, w[1:], strict=False))


def test_refetch_keeps_first_ingested_at(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "DATA", tmp_path)
    for _ in range(2):
        ingest.run("pool", True, client(FakeTed(1)), CFG, D(2026, 9, 20))
    files = sorted((tmp_path / "ted/pool/day").glob("*.parquet"))
    df = pl.read_parquet(files)
    assert len(files) == len(df) == 8
    first = df["ingested_at"].min()
    ingest.run("pool", True, client(FakeTed(1)), CFG, D(2026, 9, 20))
    assert pl.read_parquet(files)["ingested_at"].min() == first


def test_open_month_is_superseded_not_duplicated(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "DATA", tmp_path)
    cfg = {**CFG, "scope": {"start": D(2026, 9, 1)}}
    ingest.run("pool", False, client(FakeTed(1)), cfg, D(2026, 9, 5))
    first = pl.read_parquet(tmp_path / "ted/pool/month/*.parquet")["ingested_at"].min()
    ingest.run("pool", False, client(FakeTed(1)), cfg, D(2026, 9, 8))
    files = list((tmp_path / "ted/pool/month").glob("*.parquet"))
    df = pl.read_parquet(files)
    assert len(files) == 1 and len(df) == 7
    assert (df["ingested_at"] == first).sum() == 4


def test_outside_all_defence_codes():
    from src.config import outside

    dc = CFG["defence_codes"]
    assert outside(["45000000"], dc) and outside(["50000000", "79713000"], dc)
    for c in ["35811200", "50630000", "73410000", "75221000", "50841000", "80660000"]:
        assert not outside(["45000000", c], dc)
    assert set(dc) >= {p for r in CFG["routes"].values() if "cpv" in r for p in r["cpv"]}
