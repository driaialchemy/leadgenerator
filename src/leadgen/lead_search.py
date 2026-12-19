"""People and Companies search over the cached Arizona directory. Code only."""

from __future__ import annotations

import csv
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from leadgen.directory import FOLDER, _owner, fit_label, score
from leadgen.flight_recorder import append_event, recorder_path
from leadgen.industry import BANDS
from leadgen.lead_filter import FilterError, LeadFilter, parse_filter
from leadgen.llm import current_mode
from leadgen.paths import repo_root
from leadgen.schemas import FlightEvent

_BAND_RANGE = {band.id: (band.low, band.high) for band in BANDS}


@lru_cache(maxsize=4)
def load_index(root_text: str) -> dict:
    """Read the CSVs once per root and keep joined rows in memory."""
    folder = Path(root_text) / FOLDER
    with ThreadPoolExecutor(max_workers=2) as pool:
        companies_future = pool.submit(_read_csv, folder / "companies.csv")
        contacts_future = pool.submit(_read_csv, folder / "contacts.csv")
        company_list = companies_future.result()
        contact_list = contacts_future.result()
    companies = {row["company_id"]: row for row in company_list}
    by_company: dict[str, list[dict]] = {}
    people = []
    for contact in contact_list:
        by_company.setdefault(contact["company_id"], []).append(contact)
        company = companies.get(contact["company_id"])
        if company is None:
            continue
        people.append(_person_index(company, contact))
    company_rows = [
        _company_index(company, by_company.get(company["company_id"], []))
        for company in company_list
    ]
    return {
        "companies": companies,
        "contacts": by_company,
        "people": people,
        "company_rows": company_rows,
    }


def search(
    filters: LeadFilter | dict | None = None,
    root: Path | None = None,
    log_root: Path | None = None,
    today: date | None = None,
    lists_root: Path | None = None,
) -> dict:
    """Return one page of People or Companies. Empty filters return every eligible row."""
    chosen = parse_filter(filters)
    base = Path(root) if root is not None else repo_root()
    store = Path(lists_root) if lists_root is not None else (
        Path(log_root) if log_root is not None else base
    )
    day = today or date.today()
    matched, page_rows = _ranked_page(chosen, base, store, day)
    total = len(matched)
    result = {
        "view": chosen.view,
        "total": total,
        "page": chosen.page,
        "page_size": chosen.page_size,
        "rows": page_rows,
        "filters": chosen.as_log_dict(),
    }
    _log_search(Path(log_root) if log_root is not None else base, chosen, total)
    return result


def matching_rows(
    filters: LeadFilter | dict | None = None,
    root: Path | None = None,
    lists_root: Path | None = None,
    today: date | None = None,
    limit: int | None = None,
) -> list[dict]:
    """Return ranked matches with no paging. Used by export."""
    chosen = parse_filter(filters)
    base = Path(root) if root is not None else repo_root()
    store = Path(lists_root) if lists_root is not None else base
    day = today or date.today()
    matched, _page = _ranked_page(chosen, base, store, day, page_all=True)
    rows = matched if limit is None else matched[:limit]
    if chosen.view == "people":
        return [_person_result(row, day) for row in rows]
    return [_company_result(row, day) for row in rows]


def _ranked_page(
    chosen: LeadFilter,
    base: Path,
    lists_root: Path,
    day: date,
    page_all: bool = False,
) -> tuple[list[dict], list[dict]]:
    index = load_index(str(base))
    keyword = chosen.keyword.casefold()
    titles = [item.casefold() for item in chosen.job_titles]
    membership = _list_membership(chosen, lists_root)
    if chosen.view == "people":
        matched = [
            row
            for row in index["people"]
            if _person_match(row, chosen, keyword, titles, membership)
        ]
        matched.sort(key=lambda row: (-_person_score(row, day), row["name_key"]))
        if page_all:
            return matched, []
        start = (chosen.page - 1) * chosen.page_size
        page_rows = [_person_result(row, day) for row in matched[start : start + chosen.page_size]]
        return matched, page_rows
    matched = [
        row
        for row in index["company_rows"]
        if _company_match(row, chosen, keyword, titles, membership)
    ]
    matched.sort(key=lambda row: (-_company_score(row, day), row["name_key"]))
    if page_all:
        return matched, []
    start = (chosen.page - 1) * chosen.page_size
    page_rows = [_company_result(row, day) for row in matched[start : start + chosen.page_size]]
    return matched, page_rows


def _list_membership(chosen: LeadFilter, lists_root: Path) -> dict | None:
    if not chosen.saved_lists:
        return None
    from leadgen.lead_lists import load_lists

    by_name = {item["name"].casefold(): item for item in load_lists(lists_root)}
    people: set[str] = set()
    companies: set[str] = set()
    for name in chosen.saved_lists:
        found = by_name.get(name.casefold())
        if found is None:
            raise FilterError(f"Unknown list: {name}.")
        members = {str(item) for item in found.get("members") or []}
        if found.get("view") == "companies":
            companies.update(members)
        else:
            people.update(members)
    return {"people": people, "companies": companies}


def _read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _person_index(company: dict, contact: dict) -> dict:
    name = f"{contact.get('first_name', '')} {contact.get('last_name', '')}".strip()
    blob = " ".join(
        [name, contact.get("title") or "", company.get("company_name") or ""]
    ).casefold()
    return {
        "company": company,
        "contact": contact,
        "name": name,
        "name_key": name.casefold(),
        "blob": blob,
        "title": (contact.get("title") or "").casefold(),
        "held": company.get("do_not_contact") == "Yes",
        "employees": int(company.get("employees") or 0),
        "revenue": int(float(company.get("annual_revenue") or 0)),
        "score": None,
        "score_day": None,
    }


def _company_index(company: dict, contacts: list[dict]) -> dict:
    owner = _owner(contacts)
    parts = [company.get("company_name") or ""]
    contact_bits = []
    for contact in contacts:
        contact_name = f"{contact.get('first_name', '')} {contact.get('last_name', '')}".strip()
        title = contact.get("title") or ""
        parts.append(contact_name)
        parts.append(title)
        contact_bits.append(
            {
                "contact": contact,
                "title": title.casefold(),
            }
        )
    name = company.get("company_name") or ""
    return {
        "company": company,
        "contacts": contact_bits,
        "owner": owner,
        "name": name,
        "name_key": name.casefold(),
        "blob": " ".join(parts).casefold(),
        "held": company.get("do_not_contact") == "Yes",
        "employees": int(company.get("employees") or 0),
        "revenue": int(float(company.get("annual_revenue") or 0)),
        "score": None,
        "score_day": None,
    }


def _person_match(
    row: dict,
    chosen: LeadFilter,
    keyword: str,
    titles: list[str],
    membership: dict | None,
) -> bool:
    if row["held"]:
        return False
    if membership and not _person_in_lists(row, membership):
        return False
    if not _company_fields(row, chosen):
        return False
    if not _verified_ok(row["contact"].get("last_verified") or "", chosen):
        return False
    return _contact_fields(row["contact"], row["title"], row["blob"], chosen, keyword, titles)


def _company_match(
    row: dict,
    chosen: LeadFilter,
    keyword: str,
    titles: list[str],
    membership: dict | None,
) -> bool:
    if row["held"]:
        return False
    if membership and not _company_in_lists(row, membership):
        return False
    if not _company_fields(row, chosen):
        return False
    if not _verified_ok(row["company"].get("last_verified") or "", chosen):
        return False
    if keyword and keyword not in row["blob"]:
        return False
    people_filters = bool(titles or chosen.seniority or chosen.department or chosen.email_status)
    if not people_filters:
        return True
    return any(
        _contact_fields(item["contact"], item["title"], "", chosen, "", titles, keyword_on=False)
        for item in row["contacts"]
    )


def _person_in_lists(row: dict, membership: dict) -> bool:
    contact_id = str(row["contact"].get("contact_id") or "")
    company_id = str(row["company"].get("company_id") or "")
    return contact_id in membership["people"] or company_id in membership["companies"]


def _company_in_lists(row: dict, membership: dict) -> bool:
    company_id = str(row["company"].get("company_id") or "")
    if company_id in membership["companies"]:
        return True
    return any(
        str(item["contact"].get("contact_id") or "") in membership["people"]
        for item in row["contacts"]
    )


def _company_fields(row: dict, chosen: LeadFilter) -> bool:
    company = row["company"]
    if chosen.industry and not any(
        str(company.get("naics_code") or "").startswith(code) for code in chosen.industry
    ):
        return False
    if chosen.size_bands and not any(
        _BAND_RANGE[band][0] <= row["employees"] <= _BAND_RANGE[band][1] for band in chosen.size_bands
    ):
        return False
    if chosen.cities and company.get("city") not in chosen.cities:
        return False
    if chosen.time_zones and company.get("time_zone") not in chosen.time_zones:
        return False
    if chosen.revenue_min is not None and row["revenue"] < chosen.revenue_min:
        return False
    if chosen.revenue_max is not None and row["revenue"] > chosen.revenue_max:
        return False
    return True


def _verified_ok(text: str, chosen: LeadFilter) -> bool:
    if chosen.verified_after is None and chosen.verified_before is None:
        return True
    try:
        day = date.fromisoformat(str(text or "").strip())
    except ValueError:
        return False
    if chosen.verified_after is not None and day < chosen.verified_after:
        return False
    if chosen.verified_before is not None and day > chosen.verified_before:
        return False
    return True


def _contact_fields(
    contact: dict,
    title: str,
    blob: str,
    chosen: LeadFilter,
    keyword: str,
    titles: list[str],
    keyword_on: bool = True,
) -> bool:
    if keyword_on and keyword and keyword not in blob:
        return False
    if titles and not any(item in title for item in titles):
        return False
    if chosen.seniority and contact.get("seniority") not in chosen.seniority:
        return False
    if chosen.department and contact.get("department") not in chosen.department:
        return False
    if chosen.email_status and contact.get("email_status") not in chosen.email_status:
        return False
    return True


def _person_score(row: dict, day: date) -> int:
    if row["score_day"] != day:
        row["score"] = score(row["company"], row["contact"], day)
        row["score_day"] = day
    return row["score"]


def _company_score(row: dict, day: date) -> int:
    if row["score_day"] != day:
        row["score"] = score(row["company"], row["owner"], day)
        row["score_day"] = day
    return row["score"]


def _person_result(row: dict, day: date) -> dict:
    company = row["company"]
    contact = row["contact"]
    value = _person_score(row, day)
    return {
        "contact_id": contact["contact_id"],
        "company_id": company["company_id"],
        "name": row["name"],
        "title": contact.get("title") or "",
        "seniority": contact.get("seniority") or "",
        "department": contact.get("department") or "",
        "email": contact.get("email") or "",
        "email_status": contact.get("email_status") or "",
        "company": company.get("company_name") or "",
        "city": company.get("city") or "",
        "industry": company.get("naics_title") or "",
        "naics": company.get("naics_code") or "",
        "employees": company.get("employees") or "",
        "size_band": company.get("size_band") or "",
        "revenue": company.get("annual_revenue") or "",
        "time_zone": contact.get("time_zone") or company.get("time_zone") or "",
        "last_verified": contact.get("last_verified") or "",
        "score": value,
        "fit": fit_label(value),
    }


def _company_result(row: dict, day: date) -> dict:
    company = row["company"]
    owner = row["owner"]
    value = _company_score(row, day)
    name = f"{owner.get('first_name', '')} {owner.get('last_name', '')}".strip()
    return {
        "company_id": company["company_id"],
        "company": company.get("company_name") or "",
        "city": company.get("city") or "",
        "industry": company.get("naics_title") or "",
        "naics": company.get("naics_code") or "",
        "employees": company.get("employees") or "",
        "size_band": company.get("size_band") or "",
        "revenue": company.get("annual_revenue") or "",
        "time_zone": company.get("time_zone") or "",
        "contact_name": name,
        "contact_title": owner.get("title") or "",
        "email_status": owner.get("email_status") or "",
        "last_verified": company.get("last_verified") or "",
        "score": value,
        "fit": fit_label(value),
    }


def _log_search(root: Path, chosen: LeadFilter, total: int) -> None:
    noun = "people" if chosen.view == "people" else "companies"
    sentence = f"Searched {noun}. {total} matches."
    detail = f"{sentence} Filters: {json.dumps(chosen.as_log_dict(), sort_keys=True)}"
    try:
        mode = current_mode()
    except Exception:
        mode = "offline"
    event = FlightEvent(
        event_id=str(uuid4()),
        ts=datetime.now(timezone.utc).isoformat(),
        run_id="search",
        event_type="search",
        actor="search",
        mode=mode,
        status="ok",
        detail=detail,
        record_count=total,
    )
    append_event(event, recorder_path(root))


# Re-export so callers can catch one error type.
__all__ = ["FilterError", "LeadFilter", "load_index", "matching_rows", "parse_filter", "search"]
