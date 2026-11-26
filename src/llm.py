"""LLM systems (Anthropic API, structured output). Cached per notice; every call is logged.

  python -m src.llm relevance --ids FILE   rubric classifier (one of the compared systems)
  python -m src.llm tags --ids FILE        capability tags (A11) + requirement summary
  --verify reruns with the verify model, for the hard cases a caller selects.

The rubric is docs/labelling_guideline.md itself, so the model reads what the labeller read.
The model never sees CPV codes, legal basis or route (A4, A6). Needs ANTHROPIC_API_KEY,
read from the environment or from .env (never committed).
"""

import argparse
import datetime as dt
import json
import os
from typing import Literal

import polars as pl
from pydantic import BaseModel

from src.config import DATA, ROOT, load
from src.gold import corpus

CLASSES = Literal[
    "land_platforms",
    "air_platforms",
    "naval",
    "missiles_munitions",
    "c4isr_electronics",
    "cyber_software",
    "space",
    "uncrewed_counter_uas",
    "soldier_cbrn",
    "mro_logistics",
    "infrastructure",
    "rnd_studies",
]


class Relevance(BaseModel):
    label: Literal["defence_core", "dual_use", "not_defence", "cannot_tell"]
    reason: str


class Tags(BaseModel):
    capabilities: list[CLASSES]
    requirement_summary: str


def env_key() -> None:
    if os.environ.get("ANTHROPIC_API_KEY"):
        return
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text().splitlines():
            k, _, v = line.partition("=")
            if k.strip() == "ANTHROPIC_API_KEY":
                os.environ["ANTHROPIC_API_KEY"] = v.strip().strip("'\"")


def notice_text(r: dict, max_chars: int) -> str:
    lots = [x for x in r.get("lot_titles") or [] if x != r.get("title")]
    buyer = "; ".join(r.get("buyer_names") or [])
    where = ", ".join(r.get("buyer_countries") or [])
    lines = [f"Title: {r.get('title') or ''}", *(f"Lot: {x}" for x in lots[:20])]
    lines += [f"Buyer: {buyer} ({where})", f"Description: {r.get('description') or ''}"]
    return "\n".join(lines)[:max_chars]


SYSTEM = {
    "relevance": (
        "You label European public procurement notices for a research project. Apply the "
        "labelling guideline below exactly; it is the same one the human labeller uses. "
        "Answer cannot_tell only when the text does not allow a decision.\n\n"
    ),
    "tags": (
        "You tag defence-relevant European procurement notices with capability classes. "
        "Give every class the purchase clearly falls under, and none that is only a guess. "
        "Classes: land_platforms, air_platforms, naval, missiles_munitions, "
        "c4isr_electronics, cyber_software, space, uncrewed_counter_uas, soldier_cbrn "
        "(soldier equipment and CBRN protection), mro_logistics (maintenance, repair, "
        "overhaul, spare parts, logistics), infrastructure (construction and facilities), "
        "rnd_studies. Then summarise in one English sentence of at most 40 words what is "
        "being bought.\n\n"
    ),
}


def run(task: str, ids: list[str], verify: bool) -> pl.DataFrame:
    import anthropic

    env_key()
    cfg = load()["llm"]
    model = cfg["verify_model"] if verify else cfg["bulk_model"]
    schema = {"relevance": Relevance, "tags": Tags}[task]
    system = SYSTEM[task]
    if task == "relevance":
        system += (ROOT / "docs/labelling_guideline.md").read_text()
    cache = DATA / "llm" / task / model
    cache.mkdir(parents=True, exist_ok=True)
    df = corpus("full").filter(pl.col("publication_number").is_in(ids))
    client = anthropic.Anthropic()
    out = []
    for r in df.iter_rows(named=True):
        f = cache / f"{r['publication_number']}.json"
        if not f.exists():
            resp = client.messages.parse(
                model=model,
                max_tokens=cfg["max_tokens"],
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                output_config={"effort": cfg["effort"]},
                messages=[{"role": "user", "content": notice_text(r, cfg["max_chars"])}],
                output_format=schema,
            )
            rec = {
                "publication_number": r["publication_number"],
                "model": resp.model,
                "at": dt.datetime.now(dt.UTC).isoformat(),
                "stop_reason": resp.stop_reason,
                "result": resp.parsed_output.model_dump()
                if resp.stop_reason != "refusal" and resp.parsed_output
                else None,
                "usage": {
                    "in": resp.usage.input_tokens,
                    "out": resp.usage.output_tokens,
                    "cache_read": resp.usage.cache_read_input_tokens,
                },
            }
            f.write_text(json.dumps(rec, ensure_ascii=False))
        out.append(json.loads(f.read_text()))
    return pl.DataFrame(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("task", choices=["relevance", "tags"])
    ap.add_argument("--ids", required=True, help="text file, one publication number per line")
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args()
    ids = [x.strip() for x in open(a.ids) if x.strip()]
    df = run(a.task, ids, a.verify)
    print(f"{len(df)} notices; refusals: {(df['stop_reason'] == 'refusal').sum()}")


if __name__ == "__main__":
    main()
