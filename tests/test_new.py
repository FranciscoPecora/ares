from src import embed, results, translate
from src.pairs_llm import text


def test_digest_same_text_same_key():
    assert embed.digest("abc") == embed.digest("abc")
    assert embed.digest("abc") != embed.digest("abd")


def test_verdict():
    assert results.verdict(None, 0.2) == "pending"
    assert results.verdict(0.3, 0.2, 0.25) == "met"
    assert results.verdict(0.3, 0.2, 0.1).startswith("met at the point")
    assert results.verdict(0.1, 0.2) == "missed"


def test_lots_skip_title_and_empty():
    r = {"title": "A", "lot_titles": ["A", "", "B", None, "C"]}
    assert translate.lots_of(r) == ["B", "C"]


def test_pair_text_has_both_records_and_no_label():
    r = {f"{k}_{x}": f"{k}{x}" for k in "ab" for x in ("name", "country", "city", "ident")}
    t = text(r)
    assert "Record A" in t and "Record B" in t and "same" not in t.lower()


def test_landing_fills_every_placeholder_without_results():
    from src import landing

    f = {
        "n": 10,
        "langs": 2,
        "n_eforms": 9,
        "n_seed": 5,
        "spain": None,
        "h": None,
        "ret": None,
        "sup": None,
        "labelled": 0,
    }
    page = landing.render(f, {})
    assert "{{" not in page and "pending" in page and "<li><b>A1</b>" in page


def test_landing_shows_h_when_present():
    from src import landing

    h = {"H": {"share": 0.31, "ci95": [0.25, 0.37]}}
    f = {
        "n": 10,
        "langs": 2,
        "n_eforms": 9,
        "n_seed": 5,
        "spain": None,
        "h": h,
        "ret": None,
        "sup": None,
        "labelled": 600,
    }
    page = landing.render(f, {})
    assert "31%" in page and "25% to 37%" in page


def test_population_counts_the_frozen_estimate_apart_from_later_notices(tmp_path):
    import duckdb

    from src import landing

    f = tmp_path / "d.parquet"
    duckdb.sql(
        f"""copy (select * from (values
                ('1-2026', date '2026-11-20', 'eforms', 'DEU'),
                ('2-2026', date '2026-11-24', 'eforms', 'FRA'),
                ('2-2026', date '2026-11-24', 'eforms', 'FRA'),
                ('3-2026', date '2026-11-24', 'legacy', 'ITA'),
                ('4-2026', date '2026-12-02', 'eforms', 'POL')
            ) t(publication_number, publication_date, schema_era, language))
            to '{f}' (format parquet)"""
    )
    p = landing.population(str(f), "2026-11-24")
    # Up to the freeze: three notices (one listed twice), two of them eForms, two eForms languages.
    assert (p["n"], p["n_eforms"], p["langs"]) == (3, 2, 2)
    # To date: the December notice is added to both totals.
    assert (p["n_all"], p["n_eforms_all"]) == (4, 3)


def test_landing_headline_uses_the_frozen_count_and_names_later_notices():
    from src import landing

    f = {
        "n": 2_490_139,
        "n_all": 2_529_743,
        "langs": 24,
        "n_eforms": 2_461_216,
        "n_eforms_all": 2_500_820,
        "n_seed": 5,
        "spain": None,
        "h": None,
        "ret": None,
        "sup": None,
        "labelled": 0,
    }
    page = landing.render(f, {})
    assert "<b>2,490,139</b>notices" in page
    assert "2,529,743 TED notices to date (2,490,139 in the estimate)" in page
    assert "2,500,820 notices to date (2,461,216 in the estimate)" in page
    # Without a refresh the two counts are the same and the page says it once.
    same = landing.render({**f, "n_all": f["n"], "n_eforms_all": f["n_eforms"]}, {})
    assert "to date" not in same and "2,490,139 TED notices and" in same
