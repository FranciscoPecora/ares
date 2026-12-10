"""English reading aid for the label pages (A20): full title, every lot and the description.

  python -m src.translate practice     the 30 practice notices
  python -m src.translate sample       the 600 gold notices (after make gold)

A faithful translation, never a label: the prompt forbids judging or summarising, and the
model differs from the rubric classifier's. Cached in data/llm/translate/{model}/ (git-ignored,
derived source text). The original text stays on the page next to the English.
"""

import argparse
import datetime as dt
import json
from concurrent.futures import ThreadPoolExecutor

import polars as pl
from pydantic import BaseModel

from src.config import DATA, load
from src.gold import PRACTICE, SAMPLE, corpus
from src.llm import env_key

MAX_LOTS = 30
MAX_DESC = 8000
SYSTEM = (
    "You translate European public procurement notices into plain English for a research "
    "labeller who does not read the original language. Translate faithfully and completely: "
    "keep every product, quantity, unit, place, organisation and technical term. Do not "
    "summarise, shorten, explain, judge or add anything. Keep acronyms and give the expanded "
    "English meaning in brackets only when the original spells it out. Return the title, each "
    "lot title in the same order, and the description."
)


class Translation(BaseModel):
    title: str
    lots: list[str]
    description: str


def lots_of(r: dict) -> list[str]:
    return [x for x in r.get("lot_titles") or [] if x and x != r.get("title")][:MAX_LOTS]


def cache_dir():
    d = DATA / "llm/translate" / load()["llm"]["translate_model"]
    d.mkdir(parents=True, exist_ok=True)
    return d


def cached(ids: list[str]) -> dict[str, dict]:
    d = DATA / "llm/translate" / load()["llm"]["translate_model"]
    out = {}
    for p in ids:
        f = d / f"{p}.json"
        if f.exists() and (r := json.loads(f.read_text())["result"]):
            out[p] = r
    return out


def one(client, model: str, r: dict) -> None:
    f = cache_dir() / f"{r['publication_number']}.json"
    if f.exists():
        return
    lots = lots_of(r)
    body = "\n".join(
        [
            f"Language: {r.get('language')}",
            f"Title: {r.get('title') or ''}",
            f"Lots ({len(lots)}):",
            *(f"{i}. {x}" for i, x in enumerate(lots, 1)),
            f"Description: {(r.get('description') or '')[:MAX_DESC]}",
        ]
    )
    for _ in range(2):
        resp = client.messages.parse(
            model=model,
            max_tokens=8000,
            system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": body}],
            output_format=Translation,
        )
        res = resp.parsed_output
        if resp.stop_reason == "end_turn" and res and len(res.lots) == len(lots):
            break
    ok = resp.stop_reason == "end_turn" and res and len(res.lots) == len(lots)
    rec = {
        "publication_number": r["publication_number"],
        "model": resp.model,
        "at": dt.datetime.now(dt.UTC).isoformat(),
        "stop_reason": resp.stop_reason,
        "result": res.model_dump() if ok else None,
        "usage": {"in": resp.usage.input_tokens, "out": resp.usage.output_tokens},
    }
    f.write_text(json.dumps(rec, ensure_ascii=False))


def run(ids: list[str]) -> None:
    import anthropic

    env_key()
    model = load()["llm"]["translate_model"]
    df = corpus("full").filter(pl.col("publication_number").is_in(ids))
    todo = [r for r in df.iter_rows(named=True) if r["language"] != "eng"]
    client = anthropic.Anthropic(max_retries=6)
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda r: one(client, model, r), todo))
    got = cached(ids)
    usage = [
        json.loads((cache_dir() / f"{p}.json").read_text())["usage"]
        for p in ids
        if (cache_dir() / f"{p}.json").exists()
    ]
    print(
        f"{len(got)} of {len(todo)} non-English notices translated; "
        f"tokens in {sum(u['in'] for u in usage):,} out {sum(u['out'] for u in usage):,}"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["practice", "sample", "pool", "confirm"])
    a = ap.parse_args()
    if a.what == "practice":
        ids = json.loads(PRACTICE.read_text())
    elif a.what == "pool":
        from src.search import POOL

        ids = pl.read_csv(POOL, infer_schema_length=0)["publication_number"].unique().to_list()
    elif a.what == "confirm":
        from src.gold import CONFIRM

        ids = pl.read_csv(CONFIRM)["publication_number"].to_list()
    else:
        ids = pl.read_csv(SAMPLE)["publication_number"].to_list()
    run(ids)


if __name__ == "__main__":
    main()
