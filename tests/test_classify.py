import numpy as np

from src.classify import estimate, prf


def test_estimate_perfect_precision_is_count_share():
    n = {"seed_inside": 700, "seed_outside": 200, "expansion": 100}
    out = {"seed_inside": 0, "seed_outside": 200, "expansion": 100}
    t = {s: np.ones(20, bool) for s in n}
    r = estimate(n, out, t, bootstrap=50)
    assert abs(r["share"] - 0.3) < 1e-9
    assert r["ci95"] == [0.3, 0.3]


def test_estimate_corrects_for_precision():
    n = {"seed_inside": 100, "seed_outside": 100, "expansion": 100}
    out = {"seed_inside": 0, "seed_outside": 100, "expansion": 100}
    t = {
        "seed_inside": np.ones(20, bool),
        "seed_outside": np.ones(20, bool),
        "expansion": np.array([True] * 5 + [False] * 15),
    }
    r = estimate(n, out, t, bootstrap=200)
    assert abs(r["share"] - (100 + 25) / (100 + 100 + 25)) < 1e-9
    assert r["ci95"][0] <= r["share"] <= r["ci95"][1]


def test_small_stratum_is_merged():
    n = {"seed_inside": 100, "seed_outside": 100, "expansion": 100}
    out = {"seed_inside": 0, "seed_outside": 100, "expansion": 100}
    t = {
        "seed_inside": np.ones(30, bool),
        "seed_outside": np.ones(5, bool),
        "expansion": np.zeros(20, bool),
    }
    r = estimate(n, out, t, bootstrap=10)
    assert r["merged"] == {"seed_outside": "expansion"}


def test_prf():
    p, r = prf(np.array([1, 1, 0, 0], bool), np.array([1, 0, 1, 0], bool))
    assert p == 0.5 and r == 0.5
