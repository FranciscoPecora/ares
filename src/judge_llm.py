"""A22: The language model grades the retrieval pool; the human grades the 36 H2 pairs and audits 60.

  python -m src.judge_llm label    the language model grades every pool pair (cached per pair)
  python -m src.judge_llm audit    draw a random 60 non-H2 pairs and build the audit page
  python -m src.judge_llm apply    check the audit rule and write gold/retrieval_labels.json

the language model sees the query, "what counts" and the notice (English reading aid where cached), the
same things the human judging page shows, never which system retrieved it or at what rank.
H2 rests only on the human grades: the 36 pairs of a Spanish or Portuguese query with a
German or Polish notice. The model's grades on those 36 are kept only as a blind agreement check.
"""

import argparse
import datetime as dt
import json
from concurrent.futures import ThreadPoolExecutor
from typing import Literal

import numpy as np
import polars as pl
from pydantic import BaseModel

from src.config import DATA, ROOT, load
from src.gold import SHOWN, corpus
from src.llm import env_key
from src.search import JUDGED, POOL, queries

H2_FILE = ROOT / "gold/retrieval_h2_labels.json"
AUDIT_IDS = ROOT / "gold/retrieval_audit_ids.json"
AUDIT_FILE = ROOT / "gold/retrieval_audit.json"
N_AUDIT = 60
MIN_RIGHT = 57
MAX_DESC = 4000

SYSTEM = """You judge search results for a research project on European defence procurement.
You get a search question, a note on what counts as a match, and one public procurement notice.
Grade how well the notice answers the question:
- 2 relevant: the notice buys what the question asks for, as described under "what counts".
- 1 partly relevant: related but not a full match: a part of the need, a close neighbour (same
  kind of item, different type), or the need is one minor lot among many.
- 0 not relevant: unrelated to the need, even if it shares words with the question.
Judge against "what counts", not the exact query words. The notice language does not matter:
judge only what is bought. Unsure between two grades? Pick the lower one.
Give a one-sentence reason."""


class Answer(BaseModel):
    grade: Literal[0, 1, 2]
    reason: str


def h2_pair(query_id: str, language: str | None) -> bool:
    return query_id[:2] in ("es", "pt") and language in ("deu", "pol")


def items() -> list[dict]:
    from src.translate import cached

    rows = pl.read_csv(POOL, infer_schema_length=0)
    ids = rows["publication_number"].unique().to_list()
    shown = corpus("full").filter(pl.col("publication_number").is_in(ids)).select(SHOWN)
    qs = {q["id"]: q for q in queries()}
    en = cached(ids)
    out = rows.join(shown, on="publication_number", how="left").to_dicts()
    for r in out:
        r["query"], r["need"] = qs[r["query_id"]]["q"], qs[r["query_id"]]["need"]
        r["key"] = f"{r['query_id']}|{r['publication_number']}"
        r["en"] = en.get(r["publication_number"])
        r["h2"] = h2_pair(r["query_id"], r.get("language"))
    return out


def cache():
    d = DATA / "llm/judge" / load()["llm"]["judge_model"]
    d.mkdir(parents=True, exist_ok=True)
    return d


def fname(key: str) -> str:
    return key.replace("|", "__") + ".json"


def text(r: dict) -> str:
    e = r["en"]
    title = e["title"] if e else r.get("title")
    lots = e["lots"] if e else [x for x in r.get("lot_titles") or [] if x and x != r.get("title")]
    desc = (e["description"] if e else r.get("description")) or ""
    return "\n".join(
        [
            f"Question: {r['query']}",
            f"What counts: {r['need']}",
            "",
            f"Notice language: {r.get('language')}",
            f"Buyer: {'; '.join(r.get('buyer_names') or [])}",
            f"Title: {title or '(no title)'}",
            *(["Lots:", *(f"- {x}" for x in lots[:30])] if lots else []),
            f"Description: {desc[:MAX_DESC]}",
        ]
    )


def one(client, model: str, r: dict) -> None:
    f = cache() / fname(r["key"])
    if f.exists():
        return
    resp = client.messages.parse(
        model=model,
        max_tokens=1024,
        system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        output_config={"effort": "low"},
        messages=[{"role": "user", "content": text(r)}],
        output_format=Answer,
    )
    ok = resp.stop_reason == "end_turn" and resp.parsed_output
    rec = {
        "key": r["key"],
        "model": resp.model,
        "at": dt.datetime.now(dt.UTC).isoformat(),
        "stop_reason": resp.stop_reason,
        "result": resp.parsed_output.model_dump() if ok else None,
        "usage": {"in": resp.usage.input_tokens, "out": resp.usage.output_tokens},
    }
    f.write_text(json.dumps(rec, ensure_ascii=False))


def answers() -> dict[str, dict]:
    out = {}
    for f in cache().glob("*.json"):
        r = json.loads(f.read_text())
        if r["result"]:
            out[r["key"]] = r["result"]
    return out


def label() -> None:
    import anthropic

    env_key()
    model = load()["llm"]["judge_model"]
    client = anthropic.Anthropic(max_retries=6)
    rows = items()
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda r: one(client, model, r), rows))
    a = answers()
    counts: dict[int, int] = {}
    for v in a.values():
        counts[v["grade"]] = counts.get(v["grade"], 0) + 1
    print(f"{len(a)} of {len(rows)} pairs graded by {model}: {dict(sorted(counts.items()))}")


def audit() -> None:
    if AUDIT_IDS.exists():
        raise SystemExit(f"{AUDIT_IDS} exists and is frozen")
    rows = items()
    a = answers()
    if len(a) != len(rows):
        raise SystemExit(f"grade every pair first ({len(a)} of {len(rows)})")
    keys = sorted(r["key"] for r in rows if not r["h2"])
    rng = np.random.default_rng(load()["suppliers"]["seed"])
    drawn = [str(k) for k in rng.choice(keys, N_AUDIT, replace=False)]
    AUDIT_IDS.write_text(json.dumps({"random": drawn}) + "\n")
    by = {r["key"]: r for r in rows}
    out = []
    for k in drawn:
        r = dict(by[k])
        r["claude"], r["reason"] = a[k]["grade"], a[k]["reason"]
        out.append(r)
    data = json.dumps(out, default=str, ensure_ascii=False)
    safe = data.replace("<", "\\u003c").replace("\u2028", " ").replace("\u2029", " ")
    page = DATA / "label/retrieval_audit.html"
    page.write_text((ROOT / "src/judge_audit.html").read_text().replace("__ROWS__", safe))
    print(f"{len(out)} pairs to audit -> {page}")


def unwrap(p) -> dict:
    raw = json.loads(p.read_text())
    return raw.get("answers", raw)


def apply() -> None:
    a = answers()
    rows = items()
    h2_keys = {r["key"] for r in rows if r["h2"]}
    human = {k: v for k, v in unwrap(H2_FILE).items() if v.get("grade") is not None}
    if missing := h2_keys - set(human):
        raise SystemExit(f"{len(missing)} H2 pairs not graded by the human")
    v = unwrap(AUDIT_FILE)
    drawn = json.loads(AUDIT_IDS.read_text())["random"]
    if missing := set(drawn) - set(v):
        raise SystemExit(f"{len(missing)} audit pairs not answered")
    right = sum(v[k]["verdict"] == "right" for k in drawn)
    agree = sum(a[k]["grade"] == human[k]["grade"] for k in h2_keys)
    print(f"random audit: {right} of {len(drawn)} right (rule: at least {MIN_RIGHT})")
    print(f"blind agreement on the H2 pairs: {agree} of {len(h2_keys)}")
    meta = {
        "model": load()["llm"]["judge_model"],
        "random_audited": len(drawn),
        "random_right": right,
        "passed": right >= MIN_RIGHT,
        "h2_pairs": len(h2_keys),
        "h2_blind_agreement": agree,
    }
    (ROOT / "eval/retrieval_audit.json").write_text(json.dumps(meta, indent=1) + "\n")
    labels = {k: {"grade": human[k]["grade"], "source": "human"} for k in h2_keys}
    if right >= MIN_RIGHT:
        for k, x in a.items():
            if k in h2_keys:
                continue
            g, src = x["grade"], "claude"
            if k in v and v[k]["verdict"] == "wrong" and v[k].get("fix") is not None:
                g, src = int(v[k]["fix"]), "human"
            labels[k] = {"grade": g, "source": src}
    else:
        print("audit failed: only the human-graded H2 pairs are kept; nDCG is not reported (A22)")
    JUDGED.write_text(json.dumps(labels, indent=1) + "\n")
    print(f"{len(labels)} grades -> {JUDGED}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["label", "audit", "apply"])
    {"label": label, "audit": audit, "apply": apply}[ap.parse_args().step]()
