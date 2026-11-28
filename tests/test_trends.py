import numpy as np

from src import trends as T
from src.config import load

SEC = load()["trends"]["sectors"]


def test_months_and_offsets():
    ms = T.months({"first_month": "2024-11", "last_month": "2025-02"})
    assert ms == ["2024-11", "2024-12", "2025-01", "2025-02"]
    assert T.add_months("2026-10", 3) == "2027-01"


def test_sector_rules():
    assert "drones_counter_uas" in T.sector_of(["35613000"], "", SEC)
    assert "drones_counter_uas" in T.sector_of([], "Dostawa dronów rozpoznawczych", SEC)
    assert "radar_air_defence" in T.sector_of(["35722000"], "", SEC)
    # drones are excluded from military aircraft, other aircraft are not
    assert "military_aircraft" not in T.sector_of(["35613000"], "", SEC)
    assert "military_aircraft" in T.sector_of(["35611000"], "", SEC)
    # whole-word terms do not match inside other words
    assert "drones_counter_uas" not in T.sector_of([], "kaufen Sie Bauaufsicht", SEC)
    assert T.sector_of(["15000000"], "Food supplies", SEC) == []


def test_rate_ratio_interval_contains_point():
    r = T.rate_ratio(150, 100)
    assert r["ci95"][0] < r["change"] < r["ci95"][1]
    assert abs(r["change"] - 150.5 / 100.5 + 1) < 1e-9


def test_did_removes_shared_shock():
    y = np.array([10.0] * 12 + [20.0] * 6)
    c = np.array([100.0] * 12 + [200.0] * 6)
    t, k, eff = T.did(y, c, 12, 12, (0, 5))
    assert t > 0.6 and k > 0.6 and abs(eff) < 0.05


def test_forecast_beats_naive_on_trend_and_flat_gets_zero_growth():
    ms = T.months({"first_month": "2024-01", "last_month": "2026-10"})
    cfg = {"horizon": 6, "backtest_origins": 6}
    rng = np.random.default_rng(0)
    trend = rng.poisson(50 * np.exp(0.03 * np.arange(len(ms)))).astype(float)
    f = T.forecast_one(trend, ms, cfg)
    assert f["model"] == "poisson_trend_season" and f["growth_per_year"] > 0.2
    flat = np.full(len(ms), 40.0)
    g = T.forecast_one(flat, ms, cfg)
    assert g["model"] != "poisson_trend_season" or abs(g["growth_per_year"]) < 0.01
    assert all(lo <= m <= hi for lo, m, hi in zip(g["lo80"], g["mean"], g["hi80"], strict=True))
