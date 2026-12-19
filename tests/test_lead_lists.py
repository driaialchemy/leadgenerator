"""Named lists, saved searches, list-limited search, and CSV export."""

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from leadgen.flight_recorder import recorder_path
from leadgen.lead_filter import FilterError
from leadgen.lead_lists import (
    EXPORT_CAP,
    SYNTHETIC_NOTE,
    add_members,
    create_list,
    delete_list,
    export_csv,
    lists_path,
    load_lists,
    load_saved_search,
    remove_members,
    rename_list,
    save_search,
)
from leadgen.lead_search import matching_rows, search
from leadgen.paths import repo_root
from leadgen.runs_store import write_json

ROOT = repo_root()
APP = ROOT / "src" / "leadgen" / "app.py"


def test_list_round_trip_survives_a_restart(tmp_path):
    created = create_list(tmp_path, "Hot leads", "people")
    page = search(
        {"view": "people", "cities": ["Flagstaff"], "page_size": 25},
        root=ROOT,
        log_root=tmp_path,
        lists_root=tmp_path,
    )
    add_members(tmp_path, "Hot leads", page["rows"][:3])
    rename_list(tmp_path, "Hot leads", "Warm leads")
    remove_members(tmp_path, "Warm leads", [page["rows"][0]["contact_id"]])

    restarted = load_lists(tmp_path)
    assert len(restarted) == 1
    assert restarted[0]["id"] == created["id"]
    assert restarted[0]["name"] == "Warm leads"
    assert restarted[0]["members"] == [row["contact_id"] for row in page["rows"][1:3]]

    delete_list(tmp_path, "Warm leads")
    assert load_lists(tmp_path) == []
    assert load_lists(tmp_path) == []


def test_search_within_a_list_never_returns_items_outside_it(tmp_path):
    page = search(
        {"view": "people", "cities": ["Tempe"], "page_size": 25},
        root=ROOT,
        log_root=tmp_path,
        lists_root=tmp_path,
    )
    chosen = page["rows"][:4]
    create_list(tmp_path, "Tempe four", "people")
    add_members(tmp_path, "Tempe four", chosen)
    wanted = {row["contact_id"] for row in chosen}

    limited = search(
        {"view": "people", "saved_lists": ["Tempe four"], "page_size": 25},
        root=ROOT,
        log_root=tmp_path,
        lists_root=tmp_path,
    )
    assert limited["total"] == 4
    assert {row["contact_id"] for row in limited["rows"]} == wanted

    stacked = search(
        {
            "view": "people",
            "saved_lists": ["Tempe four"],
            "cities": ["Tempe"],
            "page_size": 25,
        },
        root=ROOT,
        log_root=tmp_path,
        lists_root=tmp_path,
    )
    assert stacked["total"] == 4
    assert all(row["contact_id"] in wanted for row in stacked["rows"])

    with pytest.raises(FilterError, match=r"^Unknown list: Missing\.$"):
        search(
            {"view": "people", "saved_lists": ["Missing"]},
            root=ROOT,
            log_root=tmp_path,
            lists_root=tmp_path,
        )


def test_loaded_saved_search_reproduces_the_same_results(tmp_path):
    filters = {
        "view": "people",
        "cities": ["Flagstaff"],
        "seniority": ["Owner"],
        "page_size": 25,
    }
    first = search(filters, root=ROOT, log_root=tmp_path, lists_root=tmp_path)
    save_search(tmp_path, "Flagstaff owners", filters)
    loaded = load_saved_search(tmp_path, "Flagstaff owners")
    second = search(loaded, root=ROOT, log_root=tmp_path, lists_root=tmp_path)
    assert second["total"] == first["total"]
    assert [row["contact_id"] for row in second["rows"]] == [
        row["contact_id"] for row in first["rows"]
    ]
    again = load_saved_search(tmp_path, "Flagstaff owners")
    assert again.as_log_dict()["cities"] == ["Flagstaff"]
    assert again.as_log_dict()["seniority"] == ["Owner"]


def test_export_matches_selection_and_never_passes_the_cap(tmp_path):
    page = search(
        {"view": "people", "cities": ["Mesa"], "page_size": 25},
        root=ROOT,
        log_root=tmp_path,
        lists_root=tmp_path,
    )
    selected = page["rows"][:5]
    chosen = export_csv(tmp_path, "people", selected, label="selected")
    assert chosen["count"] == 5
    assert chosen["count"] == len(selected)
    text = chosen["path"].read_text(encoding="utf-8")
    lines = text.splitlines()
    assert SYNTHETIC_NOTE in chosen["filename"] or "synthetic-data" in chosen["filename"]
    assert lines[0] == SYNTHETIC_NOTE
    assert lines[1].startswith("Contact name,")
    assert len(lines) == 7

    all_rows = matching_rows(
        {"view": "people"},
        root=ROOT,
        lists_root=tmp_path,
        limit=EXPORT_CAP,
    )
    full = export_csv(tmp_path, "people", all_rows, label="all")
    assert full["count"] == EXPORT_CAP
    assert full["count"] <= EXPORT_CAP
    assert "synthetic-data" in full["filename"]
    assert full["path"].read_text(encoding="utf-8").splitlines()[0] == SYNTHETIC_NOTE
    assert full["path"].parent == tmp_path / "runs" / "exports"


def test_list_saved_search_and_export_write_plain_log_sentences(tmp_path):
    create_list(tmp_path, "Log list", "companies")
    save_search(tmp_path, "Log search", {"view": "companies", "cities": ["Mesa"]})
    export_csv(
        tmp_path,
        "companies",
        [{"company": "Example Co", "city": "Mesa", "company_id": "AZC-1"}],
        label="selected",
    )
    details = [
        json.loads(line)["detail"]
        for line in recorder_path(tmp_path).read_text(encoding="utf-8").splitlines()
    ]
    assert any(line.startswith("Created the companies list Log list.") for line in details)
    assert any(line.startswith("Saved the search Log search.") for line in details)
    assert any(line.startswith("Exported 1 companies rows") for line in details)


def test_crash_style_write_leaves_the_previous_json_readable(tmp_path, monkeypatch):
    create_list(tmp_path, "Keep me", "people")
    before = lists_path(tmp_path).read_text(encoding="utf-8")

    def boom(self, target):
        raise OSError("crash before replace")

    monkeypatch.setattr(Path, "replace", boom)
    with pytest.raises(OSError, match="crash before replace"):
        write_json(lists_path(tmp_path), [{"id": "x", "name": "Lost", "view": "people", "members": []}])
    assert lists_path(tmp_path).read_text(encoding="utf-8") == before
    assert [item["name"] for item in load_lists(tmp_path)] == ["Keep me"]


def test_deleting_a_list_asks_for_confirmation_in_the_ui(monkeypatch, tmp_path):
    create_list(tmp_path, "Hot leads", "people")
    monkeypatch.setenv("LEADGEN_DATA_ROOT", str(tmp_path))
    monkeypatch.delenv("LEADGEN_KILL_SWITCH", raising=False)
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run(timeout=60)
    assert list(at.exception) == []
    at.button(key="nav_leads").click().run(timeout=60)
    assert list(at.exception) == []
    at.button(key="leads_delete_list").click().run(timeout=60)
    assert list(at.exception) == []
    text = _text(at)
    assert "Delete the list Hot leads?" in text
    at.button(key="leads_delete_list_cancel").click().run(timeout=60)
    assert [item["name"] for item in load_lists(tmp_path)] == ["Hot leads"]
    at.button(key="leads_delete_list").click().run(timeout=60)
    at.button(key="leads_delete_list_yes").click().run(timeout=60)
    assert load_lists(tmp_path) == []


def _text(at) -> str:
    chunks = []
    for name in ("markdown", "header", "subheader", "warning", "info", "caption", "error"):
        block = getattr(at, name, None)
        if not block:
            continue
        for item in block:
            value = getattr(item, "value", None) or getattr(item, "label", None)
            if value:
                chunks.append(str(value))
    return "\n".join(chunks)
