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
