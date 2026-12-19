"""Find-step People and Companies filters, lists, export, and Draft hand-off."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from uuid import uuid4

import streamlit as st

from leadgen.az_schema import load_field_config
from leadgen.directory import directory_records, prospect_for_contact
from leadgen.flight_recorder import append_event, recorder_path
from leadgen.industry import labels_for
from leadgen.lead_filter import CITIES, FilterError, LeadFilter
from leadgen.lead_lists import (
    EXPORT_CAP,
    ListError,
    add_members,
    create_list,
    export_csv,
    load_lists,
    load_saved_search,
    load_saved_searches,
    save_search,
)
from leadgen.lead_search import load_index, search
from leadgen.llm import current_mode, scrub
from leadgen.paths import repo_root
from leadgen.runs_store import write_json
from leadgen.schemas import FlightEvent

PAGE_SIZE = 25
FILTER_DEFAULTS = {
    "find_view": "People",
    "find_keyword": "",
    "find_job_titles": [],
    "find_seniority": [],
    "find_department": [],
    "find_saved_lists": [],
    "find_email_status": [],
    "find_revenue_min": 0,
    "find_revenue_max": 0,
    "find_use_verified_after": False,
    "find_use_verified_before": False,
    "find_page": 1,
}


def render_find_filters(root: Path, profile, killed: str) -> None:
    _ensure_defaults()
    _apply_pending(root, profile)
    allowed = load_field_config()["allowed"]
    titles = list((load_field_config().get("titles") or {}).keys())
    st.markdown("**People and companies**")
    st.caption("Set filters, then apply them. Search above still finds businesses the original way.")
    view_label = st.radio("Show", ("People", "Companies"), key="find_view", horizontal=True)
    view = "people" if view_label == "People" else "companies"
    st.text_input("Keyword", key="find_keyword", placeholder="Name, title, or company")
    st.multiselect("Job title", titles, key="find_job_titles")
    st.multiselect("Seniority", allowed["seniority"], key="find_seniority")
    st.multiselect("Department", allowed["department"], key="find_department")
    names = [item["name"] for item in load_lists(root)]
    st.multiselect("Lists", names, key="find_saved_lists")
    with st.expander("More filters"):
        st.multiselect("Email status", allowed["email_status"], key="find_email_status")
        left, right = st.columns(2)
        left.number_input("Revenue minimum", min_value=0, step=1000, key="find_revenue_min")
        right.number_input("Revenue maximum", min_value=0, step=1000, key="find_revenue_max")
        st.checkbox("Verified on or after", key="find_use_verified_after")
        if st.session_state.get("find_use_verified_after"):
            st.date_input("Last verified start", key="find_verified_after")
        st.checkbox("Verified on or before", key="find_use_verified_before")
        if st.session_state.get("find_use_verified_before"):
            st.date_input("Last verified end", key="find_verified_before")
    apply_col, clear_col = st.columns(2)
    if apply_col.button("Apply filters", key="find_apply", disabled=bool(killed)):
        st.session_state.find_page = 1
        _run_search(root, profile, view)
    if clear_col.button("Clear all", key="find_clear"):
        _clear_filters()
        st.rerun()
    if st.session_state.get("find_notice"):
        st.error(st.session_state.find_notice)
    result = st.session_state.get("find_result")
    _chips_and_save(root, profile, view, result)
    if result:
        _show_results(root, profile, result)


def render_saved_searches(root: Path) -> None:
    st.markdown("**Saved searches**")
    rows = load_saved_searches(root)
    if not rows:
        st.caption("No saved searches yet.")
        return
    for item in rows:
        name = item["name"]
        left, right = st.columns([3, 1])
        left.markdown(name)
        if right.button("Load search", key=f"prev_load_{name}"):
            st.session_state.find_pending_load = name
            st.session_state.step = "search"
            st.rerun()


def _ensure_defaults() -> None:
    for key, value in FILTER_DEFAULTS.items():
        st.session_state.setdefault(key, value)
    st.session_state.setdefault("find_notice", "")
    st.session_state.setdefault("find_result", None)
    st.session_state.setdefault("find_export_file", None)
    st.session_state.setdefault("find_new_list", "")
    st.session_state.setdefault("find_saved_name", "")
    st.session_state.setdefault("find_verified_after", date.today())
    st.session_state.setdefault("find_verified_before", date.today())


def _apply_pending(root: Path, profile) -> None:
    drop = st.session_state.pop("find_pending_drop", None)
    if drop:
        _drop_chip(drop)
        if st.session_state.get("find_result"):
            view = "people" if st.session_state.get("find_view") == "People" else "companies"
            _run_search(root, profile, view)
    name = st.session_state.pop("find_pending_load", "")
    if not name:
        return
    try:
        chosen = load_saved_search(root, name)
    except (FilterError, ListError) as exc:
        st.session_state.find_notice = str(exc)
        return
    _write_filter_widgets(chosen, profile)
    _run_search(root, profile, chosen.view)


def _write_filter_widgets(chosen: LeadFilter, profile) -> None:
    st.session_state.find_view = "People" if chosen.view == "people" else "Companies"
    st.session_state.find_keyword = chosen.keyword
    st.session_state.find_job_titles = list(chosen.job_titles)
    st.session_state.find_seniority = list(chosen.seniority)
    st.session_state.find_department = list(chosen.department)
    st.session_state.find_saved_lists = list(chosen.saved_lists)
    st.session_state.find_email_status = list(chosen.email_status)
    st.session_state.find_revenue_min = chosen.revenue_min or 0
    st.session_state.find_revenue_max = chosen.revenue_max or 0
    st.session_state.find_use_verified_after = chosen.verified_after is not None
    st.session_state.find_use_verified_before = chosen.verified_before is not None
    if chosen.verified_after is not None:
        st.session_state.find_verified_after = chosen.verified_after
    if chosen.verified_before is not None:
        st.session_state.find_verified_before = chosen.verified_before
    st.session_state.find_page = chosen.page
    if chosen.industry:
        st.session_state.industry_chips = [
            {"code": code, "title": code} for code in chosen.industry
        ]
    if chosen.size_bands:
        st.session_state.size_bands = labels_for(list(chosen.size_bands))
    if chosen.cities:
        selected = []
        wanted = set(chosen.cities)
        for metro in profile.search.metros:
            if wanted.intersection(metro.cities):
                selected.append(metro.name)
        if selected:
            st.session_state.metros = selected


def _clear_filters() -> None:
    for key, value in FILTER_DEFAULTS.items():
        st.session_state[key] = value
    st.session_state.find_notice = ""
    st.session_state.find_result = None
    st.session_state.find_export_file = None
    st.session_state.find_page = 1


def _current_filter(profile, view: str) -> LeadFilter:
    revenue_min = int(st.session_state.get("find_revenue_min") or 0)
    revenue_max = int(st.session_state.get("find_revenue_max") or 0)
    verified_after = None
    verified_before = None
    if st.session_state.get("find_use_verified_after"):
        verified_after = st.session_state.get("find_verified_after")
    if st.session_state.get("find_use_verified_before"):
        verified_before = st.session_state.get("find_verified_before")
    chips = list(st.session_state.get("industry_chips") or [])
    return LeadFilter(
        view=view,
        keyword=st.session_state.get("find_keyword") or "",
        job_titles=list(st.session_state.get("find_job_titles") or []),
        seniority=list(st.session_state.get("find_seniority") or []),
        department=list(st.session_state.get("find_department") or []),
        industry=[item["code"] for item in chips if item.get("code")],
        size_bands=list(st.session_state.get("size_bands") or []),
        cities=_metro_cities(profile),
        email_status=list(st.session_state.get("find_email_status") or []),
        saved_lists=list(st.session_state.get("find_saved_lists") or []),
        revenue_min=revenue_min or None,
        revenue_max=revenue_max or None,
        verified_after=verified_after,
        verified_before=verified_before,
        page=int(st.session_state.get("find_page") or 1),
        page_size=PAGE_SIZE,
    )


def _metro_cities(profile) -> list[str]:
    names = [metro.name for metro in profile.search.metros]
    if not names:
        return []
    selected = set(st.session_state.get("metros") or names)
    if not selected or selected == set(names):
        return []
    cities = []
    for metro in profile.search.metros:
        if metro.name not in selected:
            continue
        for city in metro.cities:
            if city in CITIES and city not in cities:
                cities.append(city)
    return cities


def _run_search(root: Path, profile, view: str) -> None:
    st.session_state.find_notice = ""
    try:
        chosen = _current_filter(profile, view)
        st.session_state.find_result = search(
            chosen,
            root=repo_root(),
            log_root=root,
            lists_root=root,
        )
        st.session_state.find_filters = chosen.as_log_dict()
    except (FilterError, ListError) as exc:
        st.session_state.find_notice = str(exc)
        st.session_state.find_result = None
    except Exception as exc:
        _log_error(root, exc)
        st.session_state.find_notice = "Something went wrong. Details saved to the logbook."
        st.session_state.find_result = None


def _chips_and_save(root: Path, profile, view: str, result: dict | None) -> None:
    chips = _active_chips(profile)
    if chips:
        columns = st.columns(min(4, len(chips)))
        for index, chip in enumerate(chips):
            if columns[index % len(columns)].button(
                f"✕ {chip['label']}",
                key=f"find_chip_{_chip_key(chip['id'])}",
            ):
                st.session_state.find_pending_drop = chip
                st.rerun()
    if result:
        total = int(result.get("total") or 0)
        noun = "people" if result.get("view") == "people" else "companies"
        st.markdown(f"**{total:,} {noun} match**")
    save_col, load_col = st.columns(2)
    save_col.text_input("Saved search name", key="find_saved_name")
    if save_col.button("Save search", key="find_save_search"):
        try:
            save_search(root, st.session_state.get("find_saved_name") or "", _current_filter(profile, view))
            st.session_state.find_notice = ""
        except (FilterError, ListError) as exc:
            st.session_state.find_notice = str(exc)
        st.rerun()
    names = [item["name"] for item in load_saved_searches(root)]
    if names:
        load_col.selectbox("Load search", names, key="find_load_name")
        if load_col.button("Load search", key="find_load_search"):
            st.session_state.find_pending_load = st.session_state.get("find_load_name") or names[0]
            st.rerun()


def _active_chips(profile) -> list[dict]:
    chips = []
    keyword = str(st.session_state.get("find_keyword") or "").strip()
    if keyword:
        chips.append({"id": "keyword", "label": f"Keyword: {keyword}", "field": "keyword"})
    for value in st.session_state.get("find_job_titles") or []:
        chips.append({"id": f"title_{value}", "label": f"Job title: {value}", "field": "job_titles", "value": value})
    for value in st.session_state.get("find_seniority") or []:
        chips.append({"id": f"seniority_{value}", "label": f"Seniority: {value}", "field": "seniority", "value": value})
    for value in st.session_state.get("find_department") or []:
        chips.append({"id": f"department_{value}", "label": f"Department: {value}", "field": "department", "value": value})
    for value in st.session_state.get("find_saved_lists") or []:
        chips.append({"id": f"list_{value}", "label": f"List: {value}", "field": "saved_lists", "value": value})
    for value in st.session_state.get("find_email_status") or []:
        chips.append({"id": f"email_{value}", "label": f"Email status: {value}", "field": "email_status", "value": value})
    revenue_min = int(st.session_state.get("find_revenue_min") or 0)
    revenue_max = int(st.session_state.get("find_revenue_max") or 0)
    if revenue_min:
        chips.append({"id": "revenue_min", "label": f"Revenue minimum: {revenue_min}", "field": "revenue_min"})
    if revenue_max:
        chips.append({"id": "revenue_max", "label": f"Revenue maximum: {revenue_max}", "field": "revenue_max"})
    if st.session_state.get("find_use_verified_after"):
        chips.append({"id": "verified_after", "label": "Last verified start", "field": "verified_after"})
    if st.session_state.get("find_use_verified_before"):
        chips.append({"id": "verified_before", "label": "Last verified end", "field": "verified_before"})
    for item in st.session_state.get("industry_chips") or []:
        chips.append(
            {
                "id": f"industry_{item.get('code')}",
                "label": f"Industry: {item.get('title')}",
                "field": "industry",
                "value": item.get("code"),
            }
        )
    for value in st.session_state.get("size_bands") or []:
        chips.append({"id": f"size_{value}", "label": f"Size: {value}", "field": "size_bands", "value": value})
    return chips


def _chip_key(value: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in str(value))


def _drop_chip(chip: dict) -> None:
    field = chip.get("field")
    value = chip.get("value")
    if field == "keyword":
        st.session_state.find_keyword = ""
    elif field in {"job_titles", "seniority", "department", "saved_lists", "email_status", "size_bands"}:
        key = {
            "job_titles": "find_job_titles",
            "seniority": "find_seniority",
            "department": "find_department",
            "saved_lists": "find_saved_lists",
            "email_status": "find_email_status",
            "size_bands": "size_bands",
        }[field]
        st.session_state[key] = [item for item in st.session_state.get(key) or [] if item != value]
    elif field == "revenue_min":
        st.session_state.find_revenue_min = 0
    elif field == "revenue_max":
        st.session_state.find_revenue_max = 0
    elif field == "verified_after":
        st.session_state.find_use_verified_after = False
    elif field == "verified_before":
        st.session_state.find_use_verified_before = False
    elif field == "industry":
        st.session_state.industry_chips = [
            item for item in st.session_state.get("industry_chips") or [] if item.get("code") != value
        ]
    st.session_state.find_page = 1


def _show_results(root: Path, profile, result: dict) -> None:
    rows = result.get("rows") or []
    view = result.get("view") or "people"
    page = int(result.get("page") or 1)
    total = int(result.get("total") or 0)
    page_size = int(result.get("page_size") or PAGE_SIZE)
    selected = []
    header = st.columns([0.4, 2, 2, 2, 1.4, 1.4, 1])
    labels = ("", "Name", "Title", "Company", "City", "Email status", "Fit score")
    for column, label in zip(header, labels):
        column.markdown(f"**{label}**" if label else "")
    for row in rows:
        ident = str(row.get("contact_id") or row.get("company_id") or "")
        cols = st.columns([0.4, 2, 2, 2, 1.4, 1.4, 1])
        checked = cols[0].checkbox("Select", key=f"find_pick_{ident}", label_visibility="collapsed")
        if view == "people":
            cols[1].markdown(row.get("name") or "")
            cols[2].markdown(row.get("title") or "")
        else:
            cols[1].markdown(row.get("company") or "")
            cols[2].markdown(row.get("contact_title") or "")
        cols[3].markdown(row.get("company") or "")
        cols[4].markdown(row.get("city") or "")
        cols[5].markdown(row.get("email_status") or "")
        cols[6].markdown(str(row.get("score") or 0))
        if checked:
            selected.append(row)
    st.session_state.find_selected = selected
    prev, nxt = st.columns(2)
    if prev.button("Previous page", key="find_prev", disabled=page <= 1):
        st.session_state.find_page = page - 1
        _run_search(root, profile, view)
        st.rerun()
    last_page = max(1, (total + page_size - 1) // page_size)
    if nxt.button("Next page", key="find_next", disabled=page >= last_page):
        st.session_state.find_page = page + 1
        _run_search(root, profile, view)
        st.rerun()
    st.text_input("New list name", key="find_new_list")
    add_col, export_col, draft_col = st.columns(3)
    if add_col.button("Add to list", key="find_add_list"):
        _add_to_list(root, view, selected)
        st.rerun()
    if export_col.button("Export CSV", key="find_export"):
        _export_selected(root, view, selected)
        st.rerun()
    if draft_col.button("Write intro email", key="find_write_intro"):
        _write_intro(root, profile, view, selected)
    exported = st.session_state.get("find_export_file")
    if exported:
        st.caption(f"Wrote {exported['count']} rows to {exported['filename']}.")
        st.download_button(
            "Download export",
            data=exported["bytes"],
            file_name=exported["filename"],
            mime="text/csv",
            key="find_download",
        )


def _add_to_list(root: Path, view: str, selected: list[dict]) -> None:
    if not selected:
        st.session_state.find_notice = "Select at least one row to add to a list."
        return
    name = str(st.session_state.get("find_new_list") or "").strip()
    existing = [item["name"] for item in load_lists(root)]
    try:
        if name and name not in existing and name.casefold() not in {item.casefold() for item in existing}:
            create_list(root, name, view)
        elif not name:
            if not existing:
                raise ListError("A name is required.")
            name = existing[0]
        add_members(root, name, selected)
        st.session_state.find_notice = ""
    except ListError as exc:
        st.session_state.find_notice = str(exc)


def _export_selected(root: Path, view: str, selected: list[dict]) -> None:
    if not selected:
        st.session_state.find_notice = "Select at least one row to export."
        return
    try:
        st.session_state.find_export_file = export_csv(root, view, selected[:EXPORT_CAP], label="selected")
        st.session_state.find_notice = ""
    except ListError as exc:
        st.session_state.find_notice = str(exc)


def _write_intro(root: Path, profile, view: str, selected: list[dict]) -> None:
    if not selected:
        st.session_state.find_notice = "Select at least one contact to write an intro email."
        return
    try:
        rows = _draft_rows(root, profile, view, selected)
        write_json(Path(root) / "runs" / "current_search.json", rows)
        st.session_state.step = "run"
        current = st.session_state.get("furthest", "search")
        if current not in {"search", "shortlist", "run", "review", "outbox"} or (
            current in {"search", "shortlist"}
        ):
            st.session_state.furthest = "run"
        st.session_state.find_notice = ""
        st.rerun()
    except Exception as exc:
        _log_error(root, exc)
        st.session_state.find_notice = "Something went wrong. Details saved to the logbook."


def _draft_rows(root: Path, profile, view: str, selected: list[dict]) -> list[dict]:
    companies, contacts = directory_records(repo_root())
    index = load_index(str(repo_root()))
    day = date.today()
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
    sender_field = str(st.session_state.get("sender_field") or "").strip()
    rows = []
    seen = set()
    for item in selected:
        company_id = str(item.get("company_id") or "")
        contact_id = str(item.get("contact_id") or "")
        company = companies.get(company_id) or (index["companies"].get(company_id) if company_id else None)
        contact = contacts.get(contact_id) if contact_id else None
        if contact is None and company_id:
            owner_rows = index["contacts"].get(company_id) or []
            contact = owner_rows[0] if owner_rows else None
            for candidate in owner_rows:
                if candidate.get("decision_role") == "Final say":
                    contact = candidate
                    break
        if company is None or contact is None:
            continue
        prospect_id = str(contact.get("contact_id") or company_id)
        if prospect_id in seen:
            continue
        seen.add(prospect_id)
        prospect = prospect_for_contact(profile, company, contact, day, prospect_id)
        attributes = dict(prospect.get("attributes") or {})
        if sender_field:
            attributes["sender_field"] = sender_field[:120]
        industry = company.get("naics_title") or ""
        if industry:
            attributes["target_market"] = industry[:120]
        prospect["attributes"] = attributes
        name = f"{contact.get('first_name', '')} {contact.get('last_name', '')}".strip()
        rows.append(
            {
                "profile_id": profile.profile_id,
                "prospect_id": prospect_id,
                "prospect": prospect,
                "business": f"{name} · {company.get('company_name') or ''}".strip(" ·"),
                "city": company.get("city") or "",
                "industry": industry,
                "contact_name": name,
                "contact_title": contact.get("title") or "",
                "channels": "Email" if contact.get("email") else "",
                "score": item.get("score") or 0,
                "fit": item.get("fit") or "",
                "searched_at": stamp,
                "search_label": "People and companies",
            }
        )
    if not rows:
        raise ListError("Those contacts could not be opened for Draft.")
    return rows


def _log_error(root: Path, exc: Exception) -> None:
    try:
        mode = current_mode()
    except Exception:
        mode = "offline"
    event = FlightEvent(
        event_id=str(uuid4()),
        ts=datetime.now(timezone.utc).isoformat(),
        run_id="search",
        event_type="error",
        actor="search",
        mode=mode,
        status="error",
        detail=scrub(str(exc))[:500],
    )
    append_event(event, recorder_path(root))
