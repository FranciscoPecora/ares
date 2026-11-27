"""A21: The language model labels the 300 supplier pairs; the human audits a random 60.

  python -m src.pairs_llm label    the language model labels every pair (cached per pair)
  python -m src.pairs_llm audit    draw the 60 (20 per band) and build the audit page
  python -m src.pairs_llm apply    check the audit rule and write gold/supplier_labels.json

the language model sees only the two records and the rules on the human label page, never a system's
output. Records with names stay local (gold/ and data/ are git-ignored for these files).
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
from src.llm import env_key
from src.suppliers import LABELS, PAIRS

AUDIT_IDS = ROOT / "gold/supplier_audit_ids.json"
AUDIT_FILE = ROOT / "gold/supplier_audit.json"
PER_BAND = 20
MIN_RIGHT = 57

SYSTEM = """You decide whether two supplier records from European public procurement award notices
are the same company. Answer:
- same: the same legal company. Different spelling, upper or lower case, legal form written
  differently (GmbH / G.m.b.H., S.A. / SA, Sp. z o.o. / spolka z ograniczona odpowiedzialnoscia),
  abbreviations, typos, or another office or branch of the same company all count as same.
- different: two separate companies, even if the names look alike, or a parent and a
  separately named subsidiary (Rheinmetall Landsysteme vs Rheinmetall Electronics).
- cannot_tell: the records do not allow a decision.
Hints: the same identifier on both sides usually means same, but notices sometimes list the
wrong number, so check the names agree. Different identifiers can still be the same company
(a VAT number on one side, a register number on the other). A different city alone does not
make them different. Shared everyday words (Security, Construction, Services) are not enough
for same. Use what you know about real companies. Give a one-sentence reason."""


class Answer(BaseModel):
    label: Literal["same", "different", "cannot_tell"]
    reason: str


def pairs() -> pl.DataFrame:
    return pl.read_csv(PAIRS, infer_schema_length=0).with_columns(pl.col("pair_id").cast(pl.Int64))


def cache():
    d = DATA / "llm/pairs" / load()["llm"]["pairs_model"]
    d.mkdir(parents=True, exist_ok=True)
    return d


def text(r: dict) -> str:
    rows = [
        f"Record {k.upper()}: name: {r[k + '_name']} | country: {r[k + '_country']} | "
        f"city: {r[k + '_city'] or '-'} | identifier: {r[k + '_ident'] or '-'}"
        for k in ("a", "b")
    ]
    return "\n".join(rows)


def one(client, model: str, r: dict) -> None:
    f = cache() / f"{r['pair_id']}.json"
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
        "pair_id": r["pair_id"],
        "model": resp.model,
        "at": dt.datetime.now(dt.UTC).isoformat(),
        "stop_reason": resp.stop_reason,
        "result": resp.parsed_output.model_dump() if ok else None,
        "usage": {"in": resp.usage.input_tokens, "out": resp.usage.output_tokens},
    }
    f.write_text(json.dumps(rec, ensure_ascii=False))


def answers() -> dict[int, dict]:
    out = {}
    for f in cache().glob("*.json"):
        r = json.loads(f.read_text())
        if r["result"]:
            out[int(r["pair_id"])] = r["result"]
    return out


def label() -> None:
    import anthropic

    env_key()
    model = load()["llm"]["pairs_model"]
    client = anthropic.Anthropic(max_retries=6)
    rows = pairs().to_dicts()
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda r: one(client, model, r), rows))
    a = answers()
    counts: dict[str, int] = {}
    for v in a.values():
        counts[v["label"]] = counts.get(v["label"], 0) + 1
    print(f"{len(a)} of {len(rows)} pairs labelled by {model}: {counts}")


def audit() -> None:
    if AUDIT_IDS.exists():
        raise SystemExit(f"{AUDIT_IDS} exists and is frozen")
    p = pairs()
    a = answers()
    if len(a) != p.height:
        raise SystemExit("label every pair first")
    rng = np.random.default_rng(load()["suppliers"]["seed"])
    ids = []
    for band in sorted(p["band"].unique()):
        b = sorted(p.filter(pl.col("band") == band)["pair_id"].to_list())
        ids += [int(x) for x in rng.choice(b, PER_BAND, replace=False)]
    extra = sorted(i for i, x in a.items() if x["label"] != "different" and i not in ids)
    AUDIT_IDS.write_text(json.dumps({"random": ids, "extra": extra}) + "\n")
    ids = ids + extra
    rng.shuffle(ids)
    rows = []
    for r in p.filter(pl.col("pair_id").is_in(ids)).to_dicts():
        rows.append(
            {
                "pair_id": r["pair_id"],
                **{f"{k}_{x}": r[f"{k}_{x}"] for k in "ab" for x in ("name", "country", "city")},
                "a_id": r["a_ident"],
                "b_id": r["b_ident"],
                "claude": a[r["pair_id"]]["label"],
                "reason": a[r["pair_id"]]["reason"],
            }
        )
    rows.sort(key=lambda r: ids.index(r["pair_id"]))
    data = json.dumps(rows, ensure_ascii=False)
    safe = data.replace("<", "\\u003c").replace("\u2028", " ").replace("\u2029", " ")
    out = DATA / "label/supplier_audit.html"
    out.write_text((ROOT / "src/pairs_audit.html").read_text().replace("__ROWS__", safe))
    print(f"{len(rows)} pairs to audit -> {out}")


def apply() -> None:
    raw = json.loads(AUDIT_FILE.read_text())
    v = {int(k): x for k, x in raw.get("answers", raw).items()}
    drawn = json.loads(AUDIT_IDS.read_text())
    ids, extra = drawn["random"], drawn["extra"]
    if set(v) != set(ids) | set(extra):
        raise SystemExit(f"{len(set(ids) | set(extra) - set(v))} audit pairs not answered")
    right = sum(v[i]["verdict"] == "right" for i in ids)
    extra_right = sum(v[i]["verdict"] == "right" for i in extra)
    print(f"random audit: {right} of {len(ids)} right (rule: at least {MIN_RIGHT})")
    print(f"same/cannot_tell audit: {extra_right} of {len(extra)} right")
    meta = {
        "random_audited": len(ids),
        "random_right": right,
        "extra_audited": len(extra),
        "extra_right": extra_right,
        "passed": right >= MIN_RIGHT,
    }
    (ROOT / "eval/supplier_audit.json").write_text(json.dumps(meta, indent=1) + "\n")
    if right < MIN_RIGHT:
        raise SystemExit("audit failed: the human labels all 300 pairs (A21)")
    a = answers()
    labels = {}
    for i, x in a.items():
        lab = x["label"]
        if i in v and v[i]["verdict"] == "wrong" and v[i].get("fix"):
            lab = v[i]["fix"]
        labels[str(i)] = {"label": lab, "source": "claude" if lab == x["label"] else "human"}
    LABELS.write_text(json.dumps(labels, indent=1) + "\n")
    print(f"{len(labels)} labels -> {LABELS}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["label", "audit", "apply"])
    {"label": label, "audit": audit, "apply": apply}[ap.parse_args().step]()
