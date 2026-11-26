"""TED Search API v3 client: pacing, retries, date windows, completeness check."""

import datetime as dt
import time
from collections.abc import Callable, Iterator

import httpx

from src.models import FIELDS


class IncompleteWindow(RuntimeError):
    pass


class Client:
    def __init__(self, cfg: dict, http: httpx.Client | None = None, sleep: Callable = time.sleep):
        self.cfg = cfg
        self.sleep = sleep
        self.http = http or httpx.Client(
            timeout=cfg["timeout_seconds"], headers={"User-Agent": cfg["user_agent"]}
        )

    def page(self, query: str, page: int, fields: list[str] | None = None) -> dict:
        body = {
            "query": query,
            "fields": fields or FIELDS,
            "limit": self.cfg["page_size"],
            "page": page,
            "paginationMode": "PAGE_NUMBER",
        }
        last = "no attempt"
        for attempt in range(self.cfg["max_retries"]):
            self.sleep(self.cfg["delay_seconds"])
            try:
                r = self.http.post(self.cfg["url"], json=body)
            except httpx.TransportError as e:
                last = repr(e)
            else:
                # A truncated or partial answer flagged by the server is not a result.
                if r.status_code == 200 and not (d := r.json()).get("timedOut"):
                    return d
                last = f"HTTP {r.status_code}"
                if r.status_code != 200 and r.status_code != 429 and r.status_code < 500:
                    raise RuntimeError(f"{last}: {r.text[:300]}")
            self.sleep(min(120, 5 * 2**attempt))
        raise RuntimeError(f"gave up after {self.cfg['max_retries']} tries: {last}")

    def window(self, start: dt.date, end: dt.date, where: str | None) -> Iterator[dict]:
        """All raw notices in [start, end]. Halves the window when it exceeds the cap."""
        dates = f"publication-date>={start:%Y%m%d} AND publication-date<={end:%Y%m%d}"
        query = (f"{where} AND " if where else "") + f"{dates} SORT BY publication-number"
        first = self.page(query, 1)
        total = first["totalNoticeCount"]
        if total > self.cfg["result_cap"]:
            if start == end:
                raise IncompleteWindow(f"{start}: {total} notices exceed the cap in a single day")
            mid = start + (end - start) // 2
            yield from self.window(start, mid, where)
            yield from self.window(mid + dt.timedelta(days=1), end, where)
            return
        got = {n["publication-number"]: n for n in first["notices"]}
        size = self.cfg["page_size"]
        for p in range(2, -(-total // size) + 1):
            for n in self.page(query, p)["notices"]:
                got[n["publication-number"]] = n
        if len(got) != total:
            raise IncompleteWindow(f"{start}..{end}: {len(got)} unique of {total}")
        yield from got.values()
