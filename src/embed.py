"""bge-m3 embeddings (CLS, normalised, float16), one .npz per corpus file. Resumable."""

import argparse
import hashlib
import time

import numpy as np
import polars as pl

from src.config import DATA, load


def text(title, lots, description, max_chars: int) -> str:
    parts = [title or "", *[x for x in lots or [] if x != title], description or ""]
    return " \n".join(p for p in parts if p)[:max_chars]


def model(cfg: dict):
    from sentence_transformers import SentenceTransformer

    m = SentenceTransformer(cfg["model"])
    m.max_seq_length = cfg["max_tokens"]
    return m


def encode(m, texts: list[str], cfg: dict) -> np.ndarray:
    return m.encode(
        texts, batch_size=cfg["batch_size"], normalize_embeddings=True, show_progress_bar=False
    ).astype(np.float16)


def texts(df: pl.DataFrame, cfg: dict) -> list[str]:
    cols = df.select("title", "lot_titles", "description").iter_rows()
    return [text(*r, cfg["max_chars"]) for r in cols]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--benchmark", type=int, help="time N pool notices and stop")
    args = ap.parse_args()
    cfg = load()["embed"]
    if args.benchmark:
        f = sorted((DATA / "ted/pool/month").glob("*.parquet"))[-2]
        df = pl.read_parquet(f).head(args.benchmark)
        m = model(cfg)
        encode(m, texts(df[:64], cfg), cfg)  # warm up
        t = time.time()
        v = encode(m, texts(df, cfg), cfg)
        dt = time.time() - t
        print(f"{m.device} {v.shape} {dt:.1f}s {len(df) / dt:.1f}/s")
        return
    m = None
    files = sorted((DATA / "ted/full/day").glob("*.parquet"))
    todo = [f for f in files if not (DATA / "embed" / (f.stem + ".npz")).exists()]
    # Identical text gets the vector already computed for it: a procedure's notices often
    # repeat title, lots and description word for word. Only repeated hashes are kept.
    need: set[bytes] = set()
    for f in todo:
        need.update(digest(t) for t in texts(read(f), cfg))
    memo: dict[bytes, np.ndarray] = {}
    for f in files:
        if f in todo:
            continue
        z = np.load(DATA / "embed" / (f.stem + ".npz"))
        df = read(f)
        for t, row in zip(texts(df, cfg), z["v"], strict=True):
            h = digest(t)
            if h in need and h not in memo:
                memo[h] = row
    print(f"{len(todo)} days to embed; {len(memo):,} texts already embedded", flush=True)
    for f in todo:
        out = DATA / "embed" / (f.stem + ".npz")
        df = read(f)
        tx = texts(df, cfg)
        hs = [digest(t) for t in tx]
        new = list(dict.fromkeys(h for h in hs if h not in memo))
        if new:
            m = m or model(cfg)
            first = {h: i for i, h in reversed(list(enumerate(hs)))}
            for h, row in zip(new, encode(m, [tx[first[h]] for h in new], cfg), strict=True):
                memo[h] = row
        v = np.stack([memo[h] for h in hs]) if hs else np.zeros((0, 1024), np.float16)
        out.parent.mkdir(exist_ok=True)
        tmp = out.with_suffix(".tmp.npz")
        np.savez(tmp, ids=df["publication_number"].to_numpy().astype(str), v=v)
        tmp.replace(out)
        print(f.stem, len(df), f"new {len(new)}", flush=True)


def read(f) -> pl.DataFrame:
    return pl.read_parquet(f).filter(pl.col("schema_era") == "eforms")


def digest(t: str) -> bytes:
    return hashlib.blake2b(t.encode(), digest_size=12).digest()


if __name__ == "__main__":
    main()
