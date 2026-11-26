import math

from src.search import BM25, ndcg, rrf, tokens, top
from src.suppliers import f1, norm


def test_tokens_fold_accents():
    assert tokens("Munição de ARTILHARIA") == ["municao", "de", "artilharia"]


def test_bm25_ranks_matching_doc_first():
    ix = BM25(["artillery shells 155 mm", "office paper", "shells for beaches"])
    s = ix.scores("155 mm artillery")
    assert top(s, 3)[0] == 0
    assert 1 not in top(s, 3)  # zero score is never returned
    assert ix.scores("unknownword").sum() == 0


def test_rrf_rewards_agreement():
    assert rrf([[1, 2, 3], [3, 1, 4]], k=60, depth=2) == [1, 3]


def test_ndcg():
    assert ndcg([2, 0, 1], [2, 1], 10) < 1
    assert ndcg([2, 1], [2, 1], 10) == 1
    assert math.isnan(ndcg([0], [0], 10))


def test_supplier_norm_and_f1():
    assert norm("Rheinmetall Landsysteme GmbH") == "rheinmetall landsysteme"
    assert norm("INDRA SISTEMAS, S.A.") == "indra sistemas"
    assert norm("Wojskowe Zakłady Uzbrojenia Sp. z o.o.") == "wojskowe zaklady uzbrojenia"
    r = f1([True, True, False], [True, False, True])
    assert r["precision"] == 0.5 and r["recall"] == 0.5
