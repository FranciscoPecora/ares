"""Label agreement (added 2026-11-29): the same person twice, and a second labeller.

  gold/labels-relabel.json   the original labeller again, blind, on 100 gold notices
  gold/labels-second.json    a second labeller on the 202 test notices
  python -m src.agreement    -> eval/agreement.json

Cohen's kappa on the three labels (defence_core, dual_use, not_defence) and on relevance
(core or dual against not), with a bootstrap interval. cannot_tell pairs are dropped.
"""

import json

import numpy as np

from src.config import ROOT

GOLD = ROOT / "gold"
REL = {"defence_core", "dual_use"}


def answers(name: str) -> dict:
    f = GOLD / f"labels-{name}.json"
    if not f.exists():
        return {}
    raw = json.loads(f.read_text())
    return {k: v["label"] for k, v in raw.get("answers", raw).items() if v.get("label")}


def kappa(a: list, b: list) -> float:
    cats = sorted(set(a) | set(b))
    n = len(a)
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def compare(first: dict, second: dict, n_boot: int = 2000) -> dict | None:
    keys = sorted(k for k in second if k in first and "cannot_tell" not in (first[k], second[k]))
    if not keys:
        return None
    a, b = [first[k] for k in keys], [second[k] for k in keys]
    ra, rb = [x in REL for x in a], [x in REL for x in b]
    rng = np.random.default_rng(0)
    boots = []
    for _ in range(n_boot):
        i = rng.integers(0, len(keys), len(keys))
        boots.append(kappa([ra[j] for j in i], [rb[j] for j in i]))
    return {
        "n": len(keys),
        "agreement_3way": sum(x == y for x, y in zip(a, b, strict=True)) / len(keys),
        "kappa_3way": kappa(a, b),
        "kappa_relevance": kappa(ra, rb),
        "kappa_relevance_ci95": [
            float(np.quantile(boots, 0.025)),
            float(np.quantile(boots, 0.975)),
        ],
        "relevant_rate": [sum(ra) / len(ra), sum(rb) / len(rb)],
    }


def main() -> None:
    orig = {**answers("train"), **answers("test")}
    out = {
        "self": compare(orig, answers("relabel")),
        "second": compare(answers("test"), answers("second")),
    }
    (ROOT / "eval/agreement.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
