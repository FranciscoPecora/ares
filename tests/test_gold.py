import datetime as dt

import numpy as np
import polars as pl
import pytest

from src import buyers, gold
from src.embed import text


def frame(n, per_proc=1):
    return pl.DataFrame(
        {
            "publication_number": [f"{i:04}" for i in range(n)],
            "procedure_id": [f"p{i // per_proc}" for i in range(n)],
            "publication_date": [dt.date(2026, 1, 1) + dt.timedelta(days=i // 3) for i in range(n)],
        }
    )


def test_draw_takes_one_per_procedure_across_strata():
    used = set()
    a = gold.draw(frame(40, 2), 10, np.random.default_rng(1), used)
    b = gold.draw(frame(40, 2), 10, np.random.default_rng(2), used)
    assert pl.concat([a, b])["procedure_id"].n_unique() == 20
    with pytest.raises(SystemExit):
        gold.draw(frame(40, 2), 1, np.random.default_rng(3), used)


def test_split_is_by_date_and_never_inside_a_day():
    d = gold.split(frame(30), 10)
    tr, te = (d.filter(pl.col("split") == s)["publication_date"] for s in ("train", "test"))
    assert tr.max() < te.min() and len(te) >= 10


def test_nearest_skips_seed_and_keeps_best():
    ids = np.array(["a", "b", "c"])
    v = np.array([[1, 0], [0.8, 0.6], [0, 1]], np.float16)
    got = gold.nearest([(ids, v)], np.array([[1, 0]], np.float32), {"a"}, 1)
    assert [i for _, i in got] == ["b"]


def test_mark_seed_uses_routes_and_buyers():
    routes = {"cpv35": {"seed": True}, "activity": {"seed": False}}
    df = pl.DataFrame(
        {
            "routes": [["cpv35"], ["activity"], ["activity"], []],
            "buyer_names": [["x"], ["Ministério da Defesa"], ["y"], []],
            "buyer_countries": [["ESP"], ["PRT"], ["PRT"], []],
        },
        schema_overrides={
            k: pl.List(pl.String) for k in ("routes", "buyer_names", "buyer_countries")
        },
    )
    got = gold.mark_seed(df, routes, {("ministerio da defesa", "PRT")})["seed"]
    assert got.to_list() == [True, True, False, False]


def test_buyers_refuse_until_accepted_and_after_edit(tmp_path, monkeypatch):
    monkeypatch.setattr(buyers, "FILE", tmp_path / "b.csv")
    monkeypatch.setattr(buyers, "LOCK", tmp_path / "lock")
    buyers.FILE.write_text("buyer,country,keep\nA,ESP,y\nB,ESP,n\n")
    with pytest.raises(SystemExit):
        buyers.reviewed()
    buyers.accept()
    assert buyers.reviewed() == {("a", "ESP")}
    buyers.FILE.write_text("buyer,country,keep\nA,ESP,n\n")
    with pytest.raises(SystemExit):
        buyers.reviewed()


def test_page_hides_codes_and_escapes_markup(tmp_path):
    row = {k: None for k in gold.SHOWN} | {"publication_number": "1", "title": "</script><b>"}
    gold.page(pl.DataFrame([row | {"cpv": "35000000"}]), tmp_path / "p.html", "t")
    html = (tmp_path / "p.html").read_text()
    assert "35000000" not in html and html.count("</script>") == 1


def test_embedding_text():
    assert text("T", ["T", "L"], "D", 100) == "T \nL \nD"
