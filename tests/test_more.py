import json

import numpy as np
import polars as pl

from src import classify, freshness, judge_llm, search_xl


def test_h2_pair_only_es_pt_queries_to_de_pl_notices():
    assert judge_llm.h2_pair("es03", "deu")
    assert judge_llm.h2_pair("pt01", "pol")
    assert not judge_llm.h2_pair("en01", "deu")
    assert not judge_llm.h2_pair("es03", "fra")


def test_judge_text_prefers_translation_and_never_shows_a_grade():
    r = {
        "query": "drones",
        "need": "military drones",
        "language": "pol",
        "buyer_names": ["X"],
        "title": "Dostawa dronów",
        "lot_titles": [],
        "description": "opis",
        "en": {"title": "Supply of drones", "lots": [], "description": "description"},
    }
    t = judge_llm.text(r)
    assert "Supply of drones" in t and "Dostawa" not in t and "grade" not in t.lower()
    r["en"] = None
    assert "Dostawa dronów" in judge_llm.text(r)
    assert judge_llm.fname("es01|123-2026") == "es01__123-2026.json"


def test_unwrap_accepts_both_answer_file_shapes(tmp_path):
    for mod in (judge_llm, search_xl):
        a, b = tmp_path / "a.json", tmp_path / "b.json"
        a.write_text(json.dumps({"answers": {"k": 1}}))
        b.write_text(json.dumps({"k": 1}))
        assert mod.unwrap(a) == mod.unwrap(b) == {"k": 1}


def test_freshness_logs_one_row_per_day(tmp_path, monkeypatch):
    log = tmp_path / "runs.csv"
    monkeypatch.setattr(freshness, "LOG", log)
    monkeypatch.setattr(
        freshness, "measure", lambda first, cfg: {"notices": 1, "fresh": 1, "share": 1.0}
    )
    freshness.main()
    freshness.main()
    assert len(log.read_text().strip().splitlines()) == 2  # header and one row


def _ppi_frames(f_pop, y_lab, f_lab):
    n = len(f_pop)
    pop = pl.DataFrame(
        {
            "publication_number": [f"p{i}" for i in range(n)],
            "stratum": ["seed_outside"] * (n // 2) + ["seed_inside"] * (n - n // 2),
            "pred": f_pop,
            "outside_35": [True] * (n // 2) + [False] * (n - n // 2),
            "outside_all": [True] * (n // 2) + [False] * (n - n // 2),
        }
    )
    m = len(y_lab)
    te = pl.DataFrame(
        {
            "publication_number": [f"p{i}" for i in range(m)],
            "stratum": ["seed_outside"] * (m // 2) + ["seed_inside"] * (m - m // 2),
            "label": ["defence_core" if y else "not_defence" for y in y_lab],
        }
    )
    return pop, te, np.array(f_lab)


def test_ppi_corrects_a_biased_classifier():
    # population: 100 outside, 100 inside; the classifier says everything outside is relevant
    # and nothing inside is, but the labels show half of each stratum is relevant
    f_pop = [True] * 100 + [False] * 100
    y = [True, False] * 10 + [True, False] * 10
    f_lab = [True] * 20 + [False] * 20
    pop, te, f = _ppi_frames(f_pop, y, f_lab)
    # labelled notices sit in the population rows with the same ids and strata
    pop = pop.with_columns(
        stratum=pl.when(pl.int_range(pl.len()) < 100)
        .then(pl.lit("seed_outside"))
        .otherwise(pl.lit("seed_inside"))
    )
    te = te.with_columns(
        publication_number=pl.Series(
            [f"p{i}" for i in range(20)] + [f"p{100 + i}" for i in range(20)]
        )
    )
    r = classify.ppi(pop, te, f, n=200)["outside_35"]
    assert abs(r["share"] - 0.5) < 1e-9  # equal sizes, equal true rates
