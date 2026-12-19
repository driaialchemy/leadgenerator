"""Stacked People and Companies search over the cached Arizona directory."""

import csv
import json
import time

import pytest

from leadgen.flight_recorder import recorder_path
from leadgen.lead_filter import FilterError, LeadFilter
from leadgen.lead_search import load_index, search
from leadgen.paths import repo_root

ROOT = repo_root()
DATA = ROOT / "sample_data" / "az_companies"


def test_each_filter_alone_narrows_people_results(tmp_path):
    empty = _search(tmp_path, {"view": "people"})
    cases = [
        {"keyword": "Roof"},
        {"job_titles": ["Owner"]},
        {"seniority": ["Owner"]},
        {"department": ["Finance"]},
        {"industry": ["resturant"]},
        {"size_bands": ["1-49"]},
        {"cities": ["Flagstaff"]},
        {"email_status": ["Verified"]},
        {"revenue_min": 5_000_000},
        {"revenue_max": 250_000},
    ]
    for extra in cases:
        found = _search(tmp_path, {"view": "people", **extra})
        assert 0 < found["total"] < empty["total"], extra
        _assert_people_match(found["rows"], extra)


def test_time_zone_filter_keeps_matching_rows(tmp_path):
    found = _search(tmp_path, {"view": "people", "time_zones": ["America/Phoenix"]})
    empty = _search(tmp_path, {"view": "people"})
    assert found["total"] == empty["total"]
    assert found["rows"]
    assert all(row["time_zone"] == "America/Phoenix" for row in found["rows"])


def test_values_inside_one_filter_are_or(tmp_path):
    owners = _search(tmp_path, {"view": "people", "seniority": ["Owner"]})
    managers = _search(tmp_path, {"view": "people", "seniority": ["Manager"]})
    both = _search(tmp_path, {"view": "people", "seniority": ["Owner", "Manager"]})
    assert both["total"] == owners["total"] + managers["total"]
    assert {row["seniority"] for row in both["rows"]} <= {"Owner", "Manager"}


def test_stacked_filters_equal_the_intersection(tmp_path):
    keyword = "Morales & Gutierrez Roof Systems"
    expected = (
        _people_ids(keyword=keyword)
        & _people_ids(seniority="Owner")
        & _people_ids(city="Phoenix")
    )
    found = _all_people_ids(
        tmp_path,
        {
            "keyword": keyword,
            "seniority": ["Owner"],
            "cities": ["Phoenix"],
        },
    )
    assert expected
    assert found == expected
    assert _search(tmp_path, {"view": "people", "keyword": keyword})["total"] == len(
        _people_ids(keyword=keyword)
    )
    assert _search(tmp_path, {"view": "people", "seniority": ["Owner"]})["total"] == len(
        _people_ids(seniority="Owner")
    )
    assert _search(tmp_path, {"view": "people", "cities": ["Phoenix"]})["total"] == len(
        _people_ids(city="Phoenix")
    )


def test_empty_filters_return_every_eligible_row(tmp_path):
    people = _search(tmp_path, {"view": "people"})
    companies = _search(tmp_path, {"view": "companies"})
    assert people["total"] == _eligible_people()
    assert companies["total"] == _eligible_companies()
    assert people["total"] > 100_000
    assert companies["total"] > 40_000


def test_verified_only_returns_no_bounced_or_no_email(tmp_path):
    found = _search(tmp_path, {"view": "people", "email_status": ["Verified"], "page_size": 100})
    assert found["total"] == _eligible_people(email_status="Verified")
    assert found["rows"]
    assert all(row["email_status"] == "Verified" for row in found["rows"])
    assert all(row["email_status"] not in {"Bounced", "No email"} for row in found["rows"])
    bounced = _first_contact(email_status="Bounced")
    mixed = _search(
        tmp_path,
        {
            "view": "people",
            "keyword": f"{bounced['first_name']} {bounced['last_name']}",
            "email_status": ["Verified"],
        },
    )
    assert all(row["contact_id"] != bounced["contact_id"] for row in mixed["rows"])


def test_unknown_filter_value_is_rejected_with_a_plain_message():
    with pytest.raises(FilterError, match=r"^Unknown seniority: Boss\.$"):
        LeadFilter(seniority=["Boss"])
    with pytest.raises(FilterError, match=r"^Unknown city: Atlantis\.$"):
        search({"cities": ["Atlantis"]})
    assert LeadFilter(saved_lists=["Hot list"]).saved_lists == ["Hot list"]


def test_full_people_search_finishes_under_two_seconds(tmp_path):
    load_index(str(ROOT))
    start = time.perf_counter()
    found = _search(tmp_path, {"view": "people"})
    elapsed = time.perf_counter() - start
    assert found["total"] == _eligible_people()
    assert elapsed < 2


def test_people_returns_contacts_and_companies_returns_one_row_per_company(tmp_path):
    people = _search(tmp_path, {"view": "people", "cities": ["Flagstaff"], "page_size": 100})
    companies = _search(tmp_path, {"view": "companies", "cities": ["Flagstaff"], "page_size": 100})
    assert people["rows"]
    assert companies["rows"]
    assert all("contact_id" in row for row in people["rows"])
    assert len({row["contact_id"] for row in people["rows"]}) == len(people["rows"])
    assert all("contact_id" not in row for row in companies["rows"])
    assert len({row["company_id"] for row in companies["rows"]}) == len(companies["rows"])
    assert companies["total"] == _eligible_companies(city="Flagstaff")
    owner_companies = _search(
        tmp_path,
        {"view": "companies", "seniority": ["Owner"], "cities": ["Flagstaff"]},
    )
    assert 0 < owner_companies["total"] <= companies["total"]


def test_page_size_and_total_count(tmp_path):
    first = _search(tmp_path, {"view": "people", "page": 1, "page_size": 25})
    fifty = _search(tmp_path, {"view": "people", "page": 1, "page_size": 50})
    hundred = _search(tmp_path, {"view": "people", "page": 1, "page_size": 100})
    second = _search(tmp_path, {"view": "people", "page": 2, "page_size": 25})
    assert first["total"] == fifty["total"] == hundred["total"] == second["total"]
    assert first["page_size"] == 25 and len(first["rows"]) == 25
    assert fifty["page_size"] == 50 and len(fifty["rows"]) == 50
    assert hundred["page_size"] == 100 and len(hundred["rows"]) == 100
    assert second["page"] == 2
    assert {row["contact_id"] for row in first["rows"]}.isdisjoint(
        {row["contact_id"] for row in second["rows"]}
    )
    scores = [row["score"] for row in first["rows"]]
    assert scores == sorted(scores, reverse=True)


def test_flight_recorder_gets_one_search_line(tmp_path):
    found = search(
        {"view": "people", "seniority": ["Owner"], "cities": ["Tempe"]},
        root=ROOT,
        log_root=tmp_path,
    )
    path = recorder_path(tmp_path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    event = json.loads(lines[0])
    assert event["event_type"] == "search"
    assert event["status"] == "ok"
    assert event["detail"].startswith(f"Searched people. {found['total']} matches.")
    assert '"seniority": ["Owner"]' in event["detail"]
    assert '"cities": ["Tempe"]' in event["detail"]
    assert event["record_count"] == found["total"]


def _search(tmp_path, filters):
    return search(filters, root=ROOT, log_root=tmp_path)


def _all_people_ids(tmp_path, filters):
    first = _search(tmp_path, {"view": "people", "page_size": 100, **filters})
    ids = {row["contact_id"] for row in first["rows"]}
    pages = (first["total"] + 99) // 100
    for page in range(2, pages + 1):
        found = _search(tmp_path, {"view": "people", "page": page, "page_size": 100, **filters})
        ids.update(row["contact_id"] for row in found["rows"])
    assert len(ids) == first["total"]
    return ids


def _assert_people_match(rows, extra):
    assert rows
    if "keyword" in extra:
        needle = extra["keyword"].casefold()
        assert all(
            needle in row["name"].casefold()
            or needle in row["title"].casefold()
            or needle in row["company"].casefold()
            for row in rows
        )
    if "job_titles" in extra:
        wanted = [item.casefold() for item in extra["job_titles"]]
        assert all(any(item in row["title"].casefold() for item in wanted) for row in rows)
    if "seniority" in extra:
        assert all(row["seniority"] in extra["seniority"] for row in rows)
    if "department" in extra:
        assert all(row["department"] in extra["department"] for row in rows)
    if "industry" in extra:
        assert all(row["naics"].startswith("722511") for row in rows)
    if "size_bands" in extra:
        assert all(row["size_band"] in extra["size_bands"] for row in rows)
    if "cities" in extra:
        assert all(row["city"] in extra["cities"] for row in rows)
    if "email_status" in extra:
        assert all(row["email_status"] in extra["email_status"] for row in rows)
    if "revenue_min" in extra:
        assert all(int(row["revenue"]) >= extra["revenue_min"] for row in rows)
    if "revenue_max" in extra:
        assert all(int(row["revenue"]) <= extra["revenue_max"] for row in rows)


def _held_company_ids():
    held = set()
    with (DATA / "companies.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["do_not_contact"] == "Yes":
                held.add(row["company_id"])
    return held


def _eligible_companies(city: str | None = None) -> int:
    count = 0
    with (DATA / "companies.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["do_not_contact"] == "Yes":
                continue
            if city and row["city"] != city:
                continue
            count += 1
    return count


def _eligible_people(email_status: str | None = None) -> int:
    held = _held_company_ids()
    count = 0
    with (DATA / "contacts.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["company_id"] in held:
                continue
            if email_status and row["email_status"] != email_status:
                continue
            count += 1
    return count


def _people_ids(
    keyword: str | None = None,
    seniority: str | None = None,
    city: str | None = None,
) -> set[str]:
    held = _held_company_ids()
    companies = {}
    with (DATA / "companies.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            companies[row["company_id"]] = row
    found = set()
    needle = (keyword or "").casefold()
    with (DATA / "contacts.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["company_id"] in held:
                continue
            company = companies[row["company_id"]]
            name = f"{row['first_name']} {row['last_name']}".strip()
            blob = f"{name} {row['title']} {company['company_name']}".casefold()
            if needle and needle not in blob:
                continue
            if seniority and row["seniority"] != seniority:
                continue
            if city and company["city"] != city:
                continue
            found.add(row["contact_id"])
    return found


def _first_contact(email_status: str) -> dict:
    held = _held_company_ids()
    with (DATA / "contacts.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["company_id"] in held:
                continue
            if row["email_status"] == email_status:
                return row
    raise AssertionError(f"No eligible contact with email status {email_status}.")
