from src import agreement, results


def test_kappa_perfect_and_chance():
    a = ["x", "y", "x", "y"]
    assert agreement.kappa(a, a) == 1.0
    # observed agreement equal to chance agreement gives zero
    assert abs(agreement.kappa(["x", "x", "y", "y"], ["x", "y", "x", "y"])) < 1e-9


def test_compare_drops_cannot_tell_and_unmatched():
    first = {"1": "defence_core", "2": "not_defence", "3": "cannot_tell", "4": "dual_use"}
    second = {"1": "dual_use", "2": "not_defence", "3": "defence_core", "9": "not_defence"}
    r = agreement.compare(first, second, n_boot=50)
    assert r["n"] == 2
    assert r["kappa_relevance"] == 1.0 and r["agreement_3way"] == 0.5


def test_wilson_three_of_ten():
    lo, hi = results.wilson(3, 10)
    assert abs(lo - 0.108) < 0.002 and abs(hi - 0.603) < 0.002
