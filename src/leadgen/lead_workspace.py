"""People and Companies workspace: filters, lists, saved searches, and export."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from leadgen.az_schema import load_field_config
from leadgen.industry import BAND_IDS, labels_for
from leadgen.lead_filter import CITIES, FilterError, LeadFilter
from leadgen.lead_lists import (
    EXPORT_CAP,
    ListError,
    add_members,
    create_list,
    delete_list,
    delete_saved_search,
    export_csv,
    load_lists,
    load_saved_search,
    load_saved_searches,
    remove_members,
    rename_list,
    save_search,
)
from leadgen.lead_search import matching_rows, search
from leadgen.paths import repo_root

FILTER_KEYS = (
    "leads_view",
    "leads_keyword",
    "leads_job_titles",
    "leads_seniority",
    "leads_department",
    "leads_industry",
    "leads_size_bands",
    "leads_cities",
    "leads_time_zones",
    "leads_email_status",
    "leads_saved_lists",
    "leads_revenue_min",
    "leads_revenue_max",
    "leads_page_size",
)


def render_workspace(root: Path, killed: str) -> None:
    st.header("People and companies")
    st.caption("Search the Arizona directory, keep named lists, and export results.")
    _apply_pending_load(root)
    _ensure_defaults()
    allowed = load_field_config()["allowed"]
    titles = list((load_field_config().get("titles") or {}).keys())
    view_label = st.radio("Show", ("People", "Companies"), key="leads_view", horizontal=True)
    view = "people" if view_label == "People" else "companies"
    st.text_input("Keyword", key="leads_keyword", placeholder="Name, title, or company")
    st.multiselect("Job titles", titles, key="leads_job_titles")
    st.multiselect("Seniority", allowed["seniority"], key="leads_seniority")
    st.multiselect("Department", allowed["department"], key="leads_department")
    st.text_input("Industry", key="leads_industry", placeholder="e.g. restaurants")
    st.multiselect("Employee size", labels_for(list(BAND_IDS)), key="leads_size_bands")
    st.multiselect("Cities", list(CITIES), key="leads_cities")
    st.multiselect("Time zones", allowed["time_zone"], key="leads_time_zones")
    st.multiselect("Email status", allowed["email_status"], key="leads_email_status")
    names = [item["name"] for item in load_lists(root)]
    st.multiselect("Search within lists", names, key="leads_saved_lists")
    left, right = st.columns(2)
    left.number_input("Revenue minimum", min_value=0, step=1000, key="leads_revenue_min")
    right.number_input("Revenue maximum", min_value=0, step=1000, key="leads_revenue_max")
    st.selectbox("Rows per page", (25, 50, 100), key="leads_page_size")
    if st.button("Search people and companies", key="leads_search", disabled=bool(killed)):
        st.session_state.leads_page = 1
        _run_search(root, view)
    if st.session_state.get("leads_notice"):
        st.error(st.session_state.leads_notice)
    result = st.session_state.get("leads_result")
    if result:
        _show_results(root, result)
    _lists_panel(root, view, result)
    _saved_panel(root)
    _export_panel(root, view, result)


def _ensure_defaults() -> None:
    st.session_state.setdefault("leads_view", "People")
    st.session_state.setdefault("leads_keyword", "")
    st.session_state.setdefault("leads_job_titles", [])
    st.session_state.setdefault("leads_seniority", [])
    st.session_state.setdefault("leads_department", [])
    st.session_state.setdefault("leads_industry", "")
    st.session_state.setdefault("leads_size_bands", [])
    st.session_state.setdefault("leads_cities", [])
    st.session_state.setdefault("leads_time_zones", [])
    st.session_state.setdefault("leads_email_status", [])
    st.session_state.setdefault("leads_saved_lists", [])
    st.session_state.setdefault("leads_revenue_min", 0)
    st.session_state.setdefault("leads_revenue_max", 0)
    st.session_state.setdefault("leads_page_size", 25)
    st.session_state.setdefault("leads_page", 1)
    st.session_state.setdefault("leads_notice", "")
    st.session_state.setdefault("leads_result", None)
    st.session_state.setdefault("leads_export", None)
    st.session_state.setdefault("leads_confirm_delete_list", "")
    st.session_state.setdefault("leads_confirm_delete_search", "")


def _current_filter(view: str) -> LeadFilter:
    industry = str(st.session_state.get("leads_industry") or "").strip()
    revenue_min = int(st.session_state.get("leads_revenue_min") or 0)
    revenue_max = int(st.session_state.get("leads_revenue_max") or 0)
    return LeadFilter(
        view=view,
        keyword=st.session_state.get("leads_keyword") or "",
        job_titles=list(st.session_state.get("leads_job_titles") or []),
        seniority=list(st.session_state.get("leads_seniority") or []),
        department=list(st.session_state.get("leads_department") or []),
        industry=[industry] if industry else [],
        size_bands=list(st.session_state.get("leads_size_bands") or []),
        cities=list(st.session_state.get("leads_cities") or []),
        time_zones=list(st.session_state.get("leads_time_zones") or []),
        email_status=list(st.session_state.get("leads_email_status") or []),
        saved_lists=list(st.session_state.get("leads_saved_lists") or []),
        revenue_min=revenue_min or None,
        revenue_max=revenue_max or None,
        page=int(st.session_state.get("leads_page") or 1),
        page_size=int(st.session_state.get("leads_page_size") or 25),
    )


def _run_search(root: Path, view: str) -> None:
    st.session_state.leads_notice = ""
    try:
        chosen = _current_filter(view)
        st.session_state.leads_result = search(
            chosen,
            root=repo_root(),
            log_root=root,
            lists_root=root,
        )
        st.session_state.leads_filters = chosen.as_log_dict()
    except (FilterError, ListError) as exc:
        st.session_state.leads_notice = str(exc)
        st.session_state.leads_result = None


def _show_results(root: Path, result: dict) -> None:
    total = int(result.get("total") or 0)
    page = int(result.get("page") or 1)
    page_size = int(result.get("page_size") or 25)
    noun = "people" if result.get("view") == "people" else "companies"
    st.markdown(f"{total} {noun} found. Page {page}.")
    rows = result.get("rows") or []
    selected = []
    for row in rows:
        ident = row.get("contact_id") or row.get("company_id")
        label = _row_label(result.get("view"), row)
        if st.checkbox(label, key=f"leads_pick_{ident}"):
            selected.append(row)
    st.session_state.leads_selected = selected
    prev, nxt = st.columns(2)
    if prev.button("Previous page", key="leads_prev", disabled=page <= 1):
        st.session_state.leads_page = page - 1
        _run_search(root, result.get("view") or "people")
        st.rerun()
    last_page = max(1, (total + page_size - 1) // page_size)
    if nxt.button("Next page", key="leads_next", disabled=page >= last_page):
        st.session_state.leads_page = page + 1
        _run_search(root, result.get("view") or "people")
        st.rerun()


def _row_label(view: str, row: dict) -> str:
    if view == "people":
        return f"{row.get('name')} · {row.get('title')} · {row.get('company')} · {row.get('city')}"
    return f"{row.get('company')} · {row.get('city')} · {row.get('industry')}"


def _lists_panel(root: Path, view: str, result: dict | None) -> None:
    st.subheader("Lists")
    st.text_input("New list name", key="leads_new_list")
    if st.button("Create list", key="leads_create_list"):
        try:
            create_list(root, st.session_state.get("leads_new_list") or "", view)
            st.session_state.leads_notice = ""
        except ListError as exc:
            st.session_state.leads_notice = str(exc)
        st.rerun()
    names = [item["name"] for item in load_lists(root)]
    if not names:
        st.info("No lists yet.")
        return
    chosen = st.selectbox("List", names, key="leads_active_list")
    st.text_input("Rename list to", key="leads_rename_list")
    if st.button("Rename list", key="leads_rename_button"):
        try:
            rename_list(root, chosen, st.session_state.get("leads_rename_list") or "")
        except ListError as exc:
            st.session_state.leads_notice = str(exc)
        st.rerun()
    add_col, page_col, remove_col = st.columns(3)
    if add_col.button("Add selected", key="leads_add_selected"):
        try:
            add_members(root, chosen, list(st.session_state.get("leads_selected") or []))
        except ListError as exc:
            st.session_state.leads_notice = str(exc)
        st.rerun()
    if page_col.button("Add all on this page", key="leads_add_page"):
        try:
            add_members(root, chosen, list((result or {}).get("rows") or []))
        except ListError as exc:
            st.session_state.leads_notice = str(exc)
        st.rerun()
    members = []
    for item in load_lists(root):
        if item["name"] == chosen:
            members = list(item.get("members") or [])
            break
    drop = st.multiselect("Remove from list", members, key="leads_remove_members")
    if remove_col.button("Remove items", key="leads_remove_button"):
        try:
            remove_members(root, chosen, drop)
        except ListError as exc:
            st.session_state.leads_notice = str(exc)
        st.rerun()
    if st.session_state.get("leads_confirm_delete_list") == chosen:
        st.warning(f"Delete the list {chosen}? This can't be undone.")
        yes, no = st.columns(2)
        if yes.button("Yes, delete list", key="leads_delete_list_yes"):
            delete_list(root, chosen)
            st.session_state.leads_confirm_delete_list = ""
            st.rerun()
        if no.button("Cancel", key="leads_delete_list_cancel"):
            st.session_state.leads_confirm_delete_list = ""
            st.rerun()
    elif st.button("Delete list", key="leads_delete_list"):
        st.session_state.leads_confirm_delete_list = chosen
        st.rerun()


def _saved_panel(root: Path) -> None:
    st.subheader("Saved searches")
    st.text_input("Saved search name", key="leads_saved_name")
    if st.button("Save current search", key="leads_save_search"):
        view = "people" if st.session_state.get("leads_view") == "People" else "companies"
        try:
            save_search(root, st.session_state.get("leads_saved_name") or "", _current_filter(view))
        except (FilterError, ListError) as exc:
            st.session_state.leads_notice = str(exc)
        st.rerun()
    names = [item["name"] for item in load_saved_searches(root)]
    if not names:
        st.info("No saved searches yet.")
        return
    chosen = st.selectbox("Saved search", names, key="leads_active_search")
    if st.button("Load saved search", key="leads_load_search"):
        st.session_state.leads_pending_load = chosen
        st.rerun()
    if st.session_state.get("leads_confirm_delete_search") == chosen:
        st.warning(f"Delete the saved search {chosen}? This can't be undone.")
        yes, no = st.columns(2)
        if yes.button("Yes, delete saved search", key="leads_delete_search_yes"):
            delete_saved_search(root, chosen)
            st.session_state.leads_confirm_delete_search = ""
            st.rerun()
        if no.button("Cancel", key="leads_delete_search_cancel"):
            st.session_state.leads_confirm_delete_search = ""
            st.rerun()
    elif st.button("Delete saved search", key="leads_delete_search"):
        st.session_state.leads_confirm_delete_search = chosen
        st.rerun()


def _export_panel(root: Path, view: str, result: dict | None) -> None:
    st.subheader("Export")
    selected = list(st.session_state.get("leads_selected") or [])
    if st.button("Export selected", key="leads_export_selected"):
        if not selected:
            st.session_state.leads_notice = "Select at least one row to export."
        else:
            st.session_state.leads_export = export_csv(root, view, selected, label="selected")
            st.session_state.leads_notice = ""
        st.rerun()
    if st.button("Export all results", key="leads_export_all"):
        if not result:
            st.session_state.leads_notice = "Run a search before exporting."
        else:
            try:
                rows = matching_rows(
                    result.get("filters") or _current_filter(view).as_log_dict(),
                    root=repo_root(),
                    lists_root=root,
                    limit=EXPORT_CAP,
                )
                st.session_state.leads_export = export_csv(root, view, rows, label="all")
                st.session_state.leads_notice = ""
            except (FilterError, ListError) as exc:
                st.session_state.leads_notice = str(exc)
        st.rerun()
    exported = st.session_state.get("leads_export")
    if exported:
        st.caption(f"Wrote {exported['count']} rows to {exported['filename']}.")
        st.download_button(
            "Download export",
            data=exported["bytes"],
            file_name=exported["filename"],
            mime="text/csv",
            key="leads_download",
        )


def _apply_pending_load(root: Path) -> None:
    name = st.session_state.pop("leads_pending_load", "")
    if not name:
        return
    try:
        chosen = load_saved_search(root, name)
    except (FilterError, ListError) as exc:
        st.session_state.leads_notice = str(exc)
        return
    st.session_state.leads_view = "People" if chosen.view == "people" else "Companies"
    st.session_state.leads_keyword = chosen.keyword
    st.session_state.leads_job_titles = list(chosen.job_titles)
    st.session_state.leads_seniority = list(chosen.seniority)
    st.session_state.leads_department = list(chosen.department)
    st.session_state.leads_industry = chosen.industry[0] if chosen.industry else ""
    from leadgen.industry import labels_for as size_labels

    st.session_state.leads_size_bands = size_labels(list(chosen.size_bands))
    st.session_state.leads_cities = list(chosen.cities)
    st.session_state.leads_time_zones = list(chosen.time_zones)
    st.session_state.leads_email_status = list(chosen.email_status)
    st.session_state.leads_saved_lists = list(chosen.saved_lists)
    st.session_state.leads_revenue_min = chosen.revenue_min or 0
    st.session_state.leads_revenue_max = chosen.revenue_max or 0
    st.session_state.leads_page_size = chosen.page_size
    st.session_state.leads_page = chosen.page
    _run_search(root, chosen.view)
