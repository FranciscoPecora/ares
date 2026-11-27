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
