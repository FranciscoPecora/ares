"""bge-m3 embeddings (CLS, normalised, float16), one .npz per corpus file. Resumable."""

import argparse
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
    for f in sorted((DATA / "ted/full/day").glob("*.parquet")):
        out = DATA / "embed" / (f.stem + ".npz")
        if out.exists():
            continue
        df = pl.read_parquet(f).filter(pl.col("schema_era") == "eforms")
        m = m or (model(cfg) if len(df) else None)
        v = encode(m, texts(df, cfg), cfg) if len(df) else np.zeros((0, 1024), np.float16)
        out.parent.mkdir(exist_ok=True)
        tmp = out.with_suffix(".tmp.npz")
        np.savez(tmp, ids=df["publication_number"].to_numpy().astype(str), v=v)
        tmp.replace(out)
        print(f.stem, len(df), flush=True)


if __name__ == "__main__":
    main()
