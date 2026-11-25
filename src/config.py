"""Load config.yaml and build the TED expert query for the pool."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def load() -> dict:
    return yaml.safe_load((ROOT / "config.yaml").read_text())


def pool_query(routes: dict) -> str:
    parts = []
    for route in routes.values():
        parts += [
            f"classification-cpv={p}" + ("" if len(p) == 8 else "*") for p in route.get("cpv", [])
        ]
        if lb := route.get("legal_basis"):
            parts.append(f"legal-basis={lb}")
        if ma := route.get("main_activity"):
            parts.append(f"main-activity={ma}")
    return "(" + " OR ".join(parts) + ")"


def match_routes(routes: dict, cpv: list[str], legal: list[str], activity: list[str]) -> list[str]:
    """Names of the routes a notice matches, recomputed locally from its own fields."""
    return [
        name
        for name, r in routes.items()
        if any(c.startswith(p) for c in cpv for p in r.get("cpv", []))
        or r.get("legal_basis") in legal
        or r.get("main_activity") in activity
    ]


def outside(cpv: list[str], prefixes: list[str]) -> bool:
    """True if no code on the notice starts with any prefix."""
    return not any(c.startswith(p) for c in cpv for p in prefixes)
