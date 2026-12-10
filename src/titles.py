"""English titles for the explorer (added 2026-12-10). A reading aid only, never a label.

TED's title field is "Country – CPV label in English – the buyer's own title". This translates
the buyer's own title of every flagged notice whose language is not English, 40 distinct titles
per request, with the bulk model (llm.bulk_model). Cached in data/llm/titles/{model}/ as one
JSON file per request: {publication title text: English}. The site shows the English title
with the original underneath, and searches both.

  python -m src.titles          translate what is missing (needs data/positives*.parquet)
"""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import duckdb
from pydantic import BaseModel

from src.config import DATA, load
from src.llm import env_key

CHUNK = 40
SYSTEM = (
    "You translate titles of European public procurement notices into plain English. Translate "
    "each title faithfully: keep products, quantities, places, organisations, reference numbers "
    "and acronyms. Do not summarise, explain, judge or add anything. Return exactly one English "
    "title per input title, in the same order."
)


class Titles(BaseModel):
    english: list[str]


def cache_dir():
    d = DATA / "llm/titles" / load()["llm"]["bulk_model"]
    d.mkdir(parents=True, exist_ok=True)
    return d


def cached() -> dict[str, str]:
    out = {}
    for f in cache_dir().glob("*.json"):
        out.update(json.loads(f.read_text())["map"])
    return out


def titles_to_do() -> list[str]:
    files = [str(p) for p in DATA.glob("positives*.parquet")]
    full = f"{DATA}/ted/full/day/*.parquet"
    rows = duckdb.sql(
        f"""select distinct n.title from read_parquet('{full}', union_by_name=true) n
            join read_parquet({files}) p using (publication_number)
            where n.language <> 'eng' and n.title is not null"""
    ).fetchall()
    done = cached()
    return sorted(t for (t,) in rows if t not in done)


def one(client, model: str, chunk: list[str]) -> int:
    key = hashlib.sha1("\n".join(chunk).encode()).hexdigest()[:16]
    f = cache_dir() / f"{key}.json"
    if f.exists():
        return 0
    body = "\n".join(f"{i}. {t[:600]}" for i, t in enumerate(chunk, 1))
    for _ in range(3):
        resp = client.messages.parse(
            model=model,
            max_tokens=16000,
            system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": f"{len(chunk)} titles:\n{body}"}],
            output_format=Titles,
        )
        res = resp.parsed_output
        if resp.stop_reason == "end_turn" and res and len(res.english) == len(chunk):
            break
    else:
        return 0  # left for the next run
    rec = {
        "model": resp.model,
        "usage": {"in": resp.usage.input_tokens, "out": resp.usage.output_tokens},
        "map": dict(zip(chunk, res.english, strict=True)),
    }
    f.write_text(json.dumps(rec, ensure_ascii=False))
    return len(chunk)


def main() -> None:
    import anthropic

    env_key()
    model = load()["llm"]["bulk_model"]
    todo = titles_to_do()
    chunks = [todo[i : i + CHUNK] for i in range(0, len(todo), CHUNK)]
    print(f"{len(todo):,} titles to translate in {len(chunks)} requests", flush=True)
    client = anthropic.Anthropic(max_retries=6)
    with ThreadPoolExecutor(8) as ex:
        done = sum(ex.map(lambda c: one(client, model, c), chunks))
    usage = [json.loads(f.read_text())["usage"] for f in cache_dir().glob("*.json")]
    print(
        f"{done:,} translated now; cache holds {len(cached()):,}; tokens in "
        f"{sum(u['in'] for u in usage):,} out {sum(u['out'] for u in usage):,}"
    )


if __name__ == "__main__":
    main()
