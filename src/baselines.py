"""No-model baselines (A10, A11). Lists live in config.yaml and are fixed before any label.

B0: any CPV code starts with 35.  B1: defence keyword list on the embedded text (A4).
Capability baseline: one keyword list per class; a notice gets every class that matches.
"""

import re
from functools import lru_cache

from src.config import load


def pattern(terms: tuple[str, ...]) -> re.Pattern:
    """`term*` is a word prefix, `term` a whole word. Word = letters/digits in any script."""
    parts = []
    for t in terms:
        body = re.escape(t.rstrip("*")).replace(r"\ ", r"\s+")
        parts.append(body + (r"\w*" if t.endswith("*") else r"(?!\w)"))
    return re.compile(r"(?<!\w)(?:" + "|".join(parts) + ")", re.IGNORECASE)


@lru_cache
def compiled() -> tuple[re.Pattern, dict[str, re.Pattern]]:
    kw = load()["keywords"]
    caps = {k: pattern(tuple(v)) for k, v in kw["capability"].items()}
    return pattern(tuple(kw["defence"])), caps


def b0(cpv: list[str]) -> bool:
    return any(c.startswith("35") for c in cpv or [])


def b1(text: str) -> bool:
    return bool(compiled()[0].search(text or ""))


def capabilities(text: str) -> list[str]:
    return [k for k, p in compiled()[1].items() if p.search(text or "")]
