"""Draft the defence buyer list. A person edits `keep`, then `accept` locks it."""

import csv
import hashlib
import re
import sys
import unicodedata

import duckdb

from src.config import DATA, ROOT

FILE = ROOT / "gold" / "buyers.csv"
LOCK = ROOT / "gold" / "buyers.reviewed"
MIN_NOTICES = 15
# Stems for defence, armed forces and army in EU languages, after accents are stripped.
WORDS = re.compile(
    r"defen[cs]|difesa|defesa|verteidig|bundeswehr|obron|obran|obramb|aizsardz|kaitse|forsvar"
    r"|forsvars|puolustus|honved|aparar|otbran|αμυν|armee|ejercito|exercito|armada\b|army|militar"
    r"|wojskow|jednostka wojskowa|krasto apsaug|sil zbrojnych|heeres|baza logistyczna|marina mil",
    re.I,
)


def norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).casefold()
    return re.sub(r"\s+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()


def suggest(name: str) -> str:
    return "y" if WORDS.search(norm(name)) else "?"


def reviewed() -> set[tuple[str, str]]:
    """Kept (normalised name, country). Refuses a file a person has not accepted as it is."""
    if not LOCK.exists() or LOCK.read_text().strip() != digest():
        raise SystemExit("gold/buyers.csv is not reviewed: edit `keep`, then `make buyers-accept`")
    return kept()


def digest() -> str:
    return hashlib.sha256(FILE.read_bytes()).hexdigest()


def kept() -> set[tuple[str, str]]:
    with FILE.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    bad = [r["buyer"] for r in rows if r["keep"].strip().lower() not in ("y", "n")]
    if bad:
        raise SystemExit(f"{FILE.name}: {len(bad)} rows have no y/n in `keep`, e.g. {bad[0]}")
    return {(norm(r["buyer"]), r["country"]) for r in rows if r["keep"].strip().lower() == "y"}


def accept() -> None:
    n = len(kept())
    LOCK.write_text(digest() + "\n")
    print(f"locked with {n} buyers kept")


def main() -> None:
    if FILE.exists():
        raise SystemExit(f"{FILE} exists; not overwriting a reviewed list")
    rows = (
        duckdb.connect()
        .execute(f"""select buyer_names[1], buyer_countries[1], count(*),
        count(*) filter (list_contains(routes, 'directive')),
        count(*) filter (list_contains(routes, 'activity'))
        from read_parquet('{DATA}/ted/pool/*/*.parquet', union_by_name=true)
        where len(buyer_names) > 0 and (list_contains(routes, 'activity')
        or list_contains(routes, 'directive')) group by 1, 2""")
        .fetchall()
    )
    groups: dict[tuple, list] = {}
    for name, country, n, d, a in rows:
        g = groups.setdefault((norm(name), country or ""), [0, 0, 0, name, 0])
        g[0], g[1], g[2] = g[0] + n, g[1] + d, g[2] + a
        if n > g[4]:
            g[3], g[4] = name, n
    out = [
        (g[3], k[1], g[0], g[1], g[2], suggest(g[3]))
        for k, g in groups.items()
        if g[0] >= MIN_NOTICES
    ]
    out.sort(key=lambda r: (r[5] != "y", -r[2], r[0]))
    FILE.parent.mkdir(exist_ok=True)
    with FILE.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        head = ["buyer", "country", "notices", "directive", "activity", "suggestion", "keep"]
        w.writerow(head)
        w.writerows([*r, "y" if r[5] == "y" else "n"] for r in out)
    print(len(out), "candidates,", sum(r[5] == "y" for r in out), "suggested y")


if __name__ == "__main__":
    accept() if sys.argv[1:] == ["accept"] else main()
