"""Spain, PLACSP Atom feed (A16). Own table, never part of a TED metric.

The feed lists entries newest first and pages backwards through `rel="next"` links; one page
is about 100 entries, a few hours of activity. A run walks back until it passes `since`.
Contact fields (phone, e-mail, contact person) are never read.
"""

import argparse
import datetime as dt
import time
import xml.etree.ElementTree as ET
import zipfile

import httpx
import polars as pl

from src.config import DATA, load
from src.ingest import log

ATOM = "{http://www.w3.org/2005/Atom}"


def local(e: ET.Element) -> str:
    return e.tag.rsplit("}", 1)[-1]


def kids(e: ET.Element | None, name: str) -> list[ET.Element]:
    return [c for c in e if local(c) == name] if e is not None else []


def kid(e: ET.Element | None, *path: str) -> ET.Element | None:
    for name in path:
        found = kids(e, name)
        e = found[0] if found else None
    return e


def txt(e: ET.Element | None, *path: str) -> str | None:
    x = kid(e, *path)
    return x.text.strip() if x is not None and x.text and x.text.strip() else None


def every(e: ET.Element | None, name: str) -> list[str]:
    if e is None:
        return []
    return [x.text.strip() for x in e.iter() if local(x) == name and x.text and x.text.strip()]


def num(s: str | None) -> float | None:
    try:
        return float(s) if s else None
    except ValueError:
        return None


def party_ids(party: ET.Element | None) -> dict[str, str]:
    out = {}
    for pid in kids(party, "PartyIdentification"):
        x = kid(pid, "ID")
        if x is not None and x.text:
            out[x.get("schemeName", "")] = x.text.strip()
    return out


def parents(lcp: ET.Element | None) -> list[str]:
    """Names up the buyer hierarchy, e.g. a unit, then Ministerio de Defensa."""
    out, p = [], kid(lcp, "ParentLocatedParty")
    while p is not None:
        name = txt(p, "PartyName", "Name")
        if name:
            out.append(name)
        p = kid(p, "ParentLocatedParty")
    return out


def entry(e: ET.Element) -> dict:
    f = kid(e, "ContractFolderStatus")
    lcp = kid(f, "LocatedContractingParty")
    party = kid(lcp, "Party")
    ids = party_ids(party)
    proj = kid(f, "ProcurementProject")
    budget = kid(proj, "BudgetAmount")
    results = kids(f, "TenderResult")
    link = kid(e, "link")
    ted = kid(f, "UUID")
    return {
        "entry_id": txt(e, "id"),
        "updated": txt(e, "updated"),
        "source_url": link.get("href") if link is not None else None,
        "folder_id": txt(f, "ContractFolderID"),
        "status": txt(f, "ContractFolderStatusCode"),
        "ted_uuid": ted.text.strip() if ted is not None and ted.text else None,
        "buyer_name": txt(party, "PartyName", "Name"),
        "buyer_nif": ids.get("NIF"),
        "buyer_dir3": ids.get("DIR3"),
        "buyer_city": txt(party, "PostalAddress", "CityName"),
        "buyer_parents": parents(lcp),
        "title": txt(proj, "Name"),
        "type_code": txt(proj, "TypeCode"),
        "cpv": list(dict.fromkeys(every(proj, "ItemClassificationCode"))),
        "estimated_value": num(txt(budget, "EstimatedOverallContractAmount")),
        "budget_ex_vat": num(txt(budget, "TaxExclusiveAmount")),
        "procedure_code": txt(f, "TenderingProcess", "ProcedureCode"),
        "over_threshold": txt(f, "TenderingProcess", "OverThresholdIndicator") == "true",
        "result_codes": [txt(r, "ResultCode") or "" for r in results],
        "received_tenders": [txt(r, "ReceivedTenderQuantity") or "" for r in results],
        "award_dates": [txt(r, "AwardDate") or "" for r in results],
        "winner_names": [txt(r, "WinningParty", "PartyName", "Name") or "" for r in results],
        "winner_ids": [txt(r, "WinningParty", "PartyIdentification", "ID") or "" for r in results],
        "awarded_ex_vat": [
            txt(r, "AwardedTenderedProject", "LegalMonetaryTotal", "TaxExclusiveAmount") or ""
            for r in results
        ],
    }


def page(xml: bytes) -> tuple[list[dict], str | None]:
    root = ET.fromstring(xml)
    nxt = next((x.get("href") for x in root.findall(ATOM + "link") if x.get("rel") == "next"), None)
    return [entry(e) for e in root.findall(ATOM + "entry")], nxt


def run(since: dt.date, http: httpx.Client | None = None, cfg: dict | None = None) -> int:
    cfg = cfg or load()["placsp"]
    http = http or httpx.Client(headers={"User-Agent": cfg["user_agent"]}, timeout=120)
    url, rows = cfg["url"], []
    for _ in range(cfg["max_pages"]):
        r = http.get(url)
        r.raise_for_status()
        got, url = page(r.content)
        rows += got
        oldest = min((x["updated"] for x in got if x["updated"]), default="")
        if not url or oldest[:10] < since.isoformat():
            break
        time.sleep(cfg["delay_seconds"])
    else:
        raise RuntimeError(f"max_pages reached before {since}; nothing written")
    rows = [x for x in rows if (x["updated"] or "")[:10] >= since.isoformat()]
    if rows:
        df = pl.DataFrame(rows, infer_schema_length=None).with_columns(
            ingested_at=pl.lit(dt.datetime.now(dt.UTC))
        )
        stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%S")
        out = DATA / "placsp" / f"{since}_{stamp}.parquet"
        out.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(out.with_suffix(".tmp"), compression="zstd")
        out.with_suffix(".tmp").replace(out)
    log({"at": dt.datetime.now(dt.UTC), "scope": "placsp", "from": since, "n": len(rows)})
    print(f"{len(rows)} PLACSP entries since {since}")
    return len(rows)


class BlockedError(RuntimeError):
    pass


def month(ym: str, http: httpx.Client | None = None, cfg: dict | None = None) -> int:
    """Monthly archive: a ZIP of Atom pages. Raw ZIP is kept in data/placsp/raw, only parsed."""
    cfg = cfg or load()["placsp"]
    out = DATA / "placsp" / "month" / f"{ym}.parquet"
    if out.exists():
        return 0
    raw = DATA / "placsp" / "raw" / f"{ym}.zip"
    raw.parent.mkdir(parents=True, exist_ok=True)
    if not raw.exists():
        http = http or httpx.Client(headers={"User-Agent": cfg["user_agent"]}, timeout=300)
        url = cfg["url"].replace(".atom", f"_{ym}.zip")
        tmp = raw.with_suffix(".part")
        for attempt in range(cfg.get("max_retries", 20)):
            have = tmp.stat().st_size if tmp.exists() else 0
            headers = {"Range": f"bytes={have}-"} if have else {}
            try:
                with http.stream("GET", url, headers=headers) as r:
                    if r.status_code == 416:  # nothing left to send
                        break
                    r.raise_for_status()
                    mode = "ab" if r.status_code == 206 else "wb"
                    chunks = r.iter_bytes(1 << 20)
                    first = next(chunks, b"")
                    if mode == "wb" and not first.startswith(b"PK"):
                        # e.g. the firewall's HTML error page, sent with status 200:
                        # never let it overwrite a partial download
                        raise BlockedError(first[:120].decode("utf-8", "replace"))
                    with tmp.open(mode) as f:
                        f.write(first)
                        for chunk in chunks:
                            f.write(chunk)
                break
            except BlockedError as e:
                print(f"{ym}: attempt {attempt + 1} blocked ({e}); waiting")
                time.sleep(900)
            except (httpx.TransportError, httpx.HTTPStatusError) as e:
                print(f"{ym}: attempt {attempt + 1} stopped at {have} bytes ({e!r}); resuming")
                time.sleep(min(60, 5 * 2**attempt))
        else:
            raise RuntimeError(f"{ym}: download did not finish")
        zipfile.ZipFile(tmp).testzip()  # a truncated file fails here, before it is kept
        tmp.replace(raw)
    rows: dict[tuple, dict] = {}
    with zipfile.ZipFile(raw) as z:
        for name in z.namelist():
            if name.endswith(".atom"):
                for x in page(z.read(name))[0]:
                    rows[(x["entry_id"], x["updated"])] = x
    df = pl.DataFrame(list(rows.values()), infer_schema_length=None).with_columns(
        ingested_at=pl.lit(dt.datetime.now(dt.UTC))
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(out.with_suffix(".tmp"), compression="zstd")
    out.with_suffix(".tmp").replace(out)
    log({"at": dt.datetime.now(dt.UTC), "scope": "placsp-month", "month": ym, "n": len(df)})
    print(f"{ym}: {len(df)} PLACSP entries")
    return len(df)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=2, help="walk the live feed back N days")
    ap.add_argument("--months", nargs="*", help="YYYYMM archives instead of the live feed")
    a = ap.parse_args()
    if a.months:
        for ym in a.months:
            month(ym)
    else:
        run(dt.date.today() - dt.timedelta(days=a.days))
