"""The notice contract. `python -m src.models` exports it as JSON Schema."""

import datetime as dt
import json
from typing import Any, Literal

from pydantic import BaseModel

from src.config import ROOT, match_routes

# No contact, e-mail or phone fields, by design (SPEC section 7).
FIELDS = [
    "publication-number", "publication-date", "dispatch-date", "notice-title", "title-proc",
    "title-lot", "description-proc", "official-language", "classification-cpv",
    "main-classification-proc", "legal-basis", "buyer-name", "buyer-country", "buyer-identifier",
    "buyer-legal-type", "main-activity", "notice-type", "notice-subtype", "form-type",
    "procedure-identifier", "procedure-type", "total-value", "total-value-cur",
    "estimated-value-proc", "estimated-value-cur-proc", "winner-name", "winner-country",
    "winner-identifier", "winner-decision-date", "received-submissions-type-val",
    "received-submissions-type-code",
]  # fmt: skip


class Notice(BaseModel):
    publication_number: str
    publication_date: dt.date
    dispatch_date: dt.date | None = None
    schema_era: Literal["eforms", "legacy"]
    language: str | None = None
    title: str | None = None  # buyer's own language
    title_en: str | None = None  # TED's English notice title (country, CPV label, own title)
    lot_titles: list[str] = []
    description: str | None = None
    cpv: list[str] = []
    cpv_main: list[str] = []
    legal_basis: list[str] = []
    buyer_names: list[str] = []
    buyer_countries: list[str] = []
    buyer_ids: list[str] = []
    buyer_legal_types: list[str] = []
    main_activities: list[str] = []
    notice_type: str | None = None
    notice_subtype: str | None = None
    form_type: str | None = None
    procedure_id: str | None = None
    procedure_type: str | None = None
    total_value: float | None = None
    total_value_cur: list[str] = []
    estimated_value: float | None = None
    estimated_value_cur: list[str] = []
    winner_names: list[str] = []
    winner_countries: list[str] = []
    winner_ids: list[str] = []
    winner_decision_dates: list[str] = []
    # Parallel lists as sent, one entry per statistic per lot. Interpreted in week 5.
    submission_counts: list[str] = []
    submission_codes: list[str] = []
    routes: list[str] = []
    outside_35: bool
    source_url: str
    ingested_at: dt.datetime


def as_list(v: Any) -> list[str]:
    if v is None:
        return []
    return [str(x) for x in v if x is not None] if isinstance(v, list) else [str(v)]


def uniq(v: Any) -> list[str]:
    return list(dict.fromkeys(as_list(v)))


def flatten(v: Any, lang: str | None = None) -> list[str]:
    """TED text is {lang: str | [str]}. Prefer `lang`, else the first language sent."""
    if not isinstance(v, dict):
        return as_list(v)
    if not v:
        return []
    key = lang if lang in v else next(iter(v))
    return as_list(v[key])


def one(values: list[str]) -> str | None:
    return values[0] if values else None


def number(v: Any) -> float | None:
    """A single value only. Several values are not summed here: currencies may differ."""
    values = as_list(v)
    try:
        return float(values[0]) if len(values) == 1 else None
    except ValueError:
        return None


def day(v: Any) -> dt.date | None:
    s = one(as_list(v))
    return dt.date.fromisoformat(s[:10]) if s else None


def parse(raw: dict, routes: dict, now: dt.datetime) -> Notice:
    g = raw.get
    lang = one(as_list(g("official-language")))
    lang = lang.lower() if lang else None
    cpv = uniq(g("classification-cpv"))
    legal, activity = uniq(g("legal-basis")), uniq(g("main-activity"))
    pub = g("publication-number")
    return Notice(
        publication_number=pub,
        publication_date=day(g("publication-date")),
        dispatch_date=day(g("dispatch-date")),
        schema_era="eforms" if g("notice-subtype") else "legacy",
        language=lang,
        title=one(flatten(g("title-proc"), lang)) or one(flatten(g("notice-title"), lang)),
        title_en=one(flatten(g("notice-title"), "eng")),
        lot_titles=list(dict.fromkeys(flatten(g("title-lot"), lang))),
        description=one(flatten(g("description-proc"), lang)),
        cpv=cpv,
        cpv_main=uniq(g("main-classification-proc")),
        legal_basis=legal,
        buyer_names=list(dict.fromkeys(flatten(g("buyer-name"), lang))),
        buyer_countries=uniq(g("buyer-country")),
        buyer_ids=uniq(g("buyer-identifier")),
        buyer_legal_types=uniq(g("buyer-legal-type")),
        main_activities=activity,
        notice_type=one(as_list(g("notice-type"))),
        notice_subtype=one(as_list(g("notice-subtype"))),
        form_type=one(as_list(g("form-type"))),
        procedure_id=one(as_list(g("procedure-identifier"))),
        procedure_type=one(as_list(g("procedure-type"))),
        total_value=number(g("total-value")),
        total_value_cur=uniq(g("total-value-cur")),
        estimated_value=number(g("estimated-value-proc")),
        estimated_value_cur=uniq(g("estimated-value-cur-proc")),
        winner_names=list(dict.fromkeys(flatten(g("winner-name"), lang))),
        winner_countries=uniq(g("winner-country")),
        winner_ids=uniq(g("winner-identifier")),
        winner_decision_dates=uniq(g("winner-decision-date")),
        submission_counts=as_list(g("received-submissions-type-val")),
        submission_codes=as_list(g("received-submissions-type-code")),
        routes=match_routes(routes, cpv, legal, activity),
        outside_35=not any(c.startswith("35") for c in cpv),
        source_url=f"https://ted.europa.eu/en/notice/-/detail/{pub}",
        ingested_at=now,
    )


if __name__ == "__main__":
    out = ROOT / "schema" / "notice.schema.json"
    out.write_text(json.dumps(Notice.model_json_schema(), indent=2) + "\n")
    print(out.relative_to(ROOT))
