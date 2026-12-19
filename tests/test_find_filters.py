"""Find Apply filters, chips, lists, export, and Draft hand-off."""

from datetime import date, timedelta

from streamlit.testing.v1 import AppTest

from leadgen.lead_search import search
from leadgen.paths import repo_root

APP = repo_root() / "src" / "leadgen" / "app.py"


def test_last_verified_dates_narrow_people_and_companies(tmp_path):
    recent = (date.today() - timedelta(days=30)).isoformat()
    people = search(
        {"view": "people", "verified_after": recent, "page_size": 25},
        root=repo_root(),
        log_root=tmp_path,
        lists_root=tmp_path,
    )
    older = search(
        {"view": "people", "page_size": 25},
        root=repo_root(),
        log_root=tmp_path,
        lists_root=tmp_path,
    )
    companies = search(
        {"view": "companies", "verified_after": recent, "page_size": 25},
        root=repo_root(),
        log_root=tmp_path,
        lists_root=tmp_path,
    )
    assert 0 < people["total"] < older["total"]
    assert people["rows"]
    assert all(row["last_verified"] >= recent for row in people["rows"])
    assert companies["rows"]
    assert all(row["last_verified"] >= recent for row in companies["rows"])


def test_apply_filters_runs_only_after_the_button(monkeypatch, tmp_path):
    at = _open(monkeypatch, tmp_path)
    at.multiselect(key="find_seniority").set_value(["Owner"]).run(timeout=60)
    _ok(at)
    assert at.session_state["find_result"] is None
    assert "people match" not in _text(at)
    at.button(key="find_apply").click().run(timeout=60)
    _ok(at)
    text = _text(at)
    assert "people match" in text
    result = at.session_state["find_result"]
    assert result["total"] > 0
    assert all(row["seniority"] == "Owner" for row in result["rows"])


def test_removing_a_chip_drops_that_filter(monkeypatch, tmp_path):
    at = _open(monkeypatch, tmp_path)
    at.multiselect(key="find_seniority").set_value(["Owner"]).run(timeout=60)
    at.button(key="find_apply").click().run(timeout=60)
    _ok(at)
    owner_total = at.session_state["find_result"]["total"]
    at.button(key="find_chip_seniority_Owner").click().run(timeout=60)
    _ok(at)
    assert at.multiselect(key="find_seniority").value == []
    assert at.session_state["find_result"]["total"] > owner_total
    assert "Seniority: Owner" not in _text(at)


def test_more_filters_change_the_result(monkeypatch, tmp_path):
    at = _open(monkeypatch, tmp_path)
    at.button(key="find_apply").click().run(timeout=60)
    _ok(at)
    empty_total = at.session_state["find_result"]["total"]
    at.multiselect(key="find_email_status").set_value(["Verified"]).run(timeout=60)
    at.number_input(key="find_revenue_min").set_value(5_000_000).run(timeout=60)
    at.checkbox(key="find_use_verified_after").set_value(True).run(timeout=60)
    at.date_input(key="find_verified_after").set_value(date.today() - timedelta(days=30)).run(timeout=60)
    at.button(key="find_apply").click().run(timeout=60)
    _ok(at)
    result = at.session_state["find_result"]
    assert 0 < result["total"] < empty_total
    assert all(row["email_status"] == "Verified" for row in result["rows"])
    assert all(int(float(row["revenue"] or 0)) >= 5_000_000 for row in result["rows"])
    start = (date.today() - timedelta(days=30)).isoformat()
    assert all(row["last_verified"] >= start for row in result["rows"])


def test_checking_a_row_keeps_filter_values(monkeypatch, tmp_path):
    at = _open(monkeypatch, tmp_path)
    at.text_input(key="find_keyword").set_value("Roof").run(timeout=60)
    at.multiselect(key="find_seniority").set_value(["Owner"]).run(timeout=60)
    at.button(key="find_apply").click().run(timeout=60)
    _ok(at)
    row = at.session_state["find_result"]["rows"][0]
    at.checkbox(key=f"find_pick_{row['contact_id']}").set_value(True).run(timeout=60)
    _ok(at)
    assert at.text_input(key="find_keyword").value == "Roof"
    assert at.multiselect(key="find_seniority").value == ["Owner"]
    assert at.session_state["find_result"]["rows"][0]["contact_id"] == row["contact_id"]


def test_add_to_list_writes_the_selected_ids(monkeypatch, tmp_path):
    at = _applied_owner(monkeypatch, tmp_path)
    rows = at.session_state["find_result"]["rows"][:3]
    for row in rows:
        at.checkbox(key=f"find_pick_{row['contact_id']}").set_value(True).run(timeout=60)
    at.text_input(key="find_new_list").set_value("Owner list").run(timeout=60)
    at.button(key="find_add_list").click().run(timeout=60)
    _ok(at)
    saved = (tmp_path / "runs" / "lead_lists.json").read_text(encoding="utf-8")
    for row in rows:
        assert row["contact_id"] in saved
    assert "Owner list" in saved


def test_export_writes_a_synthetic_csv(monkeypatch, tmp_path):
    at = _applied_owner(monkeypatch, tmp_path)
    row = at.session_state["find_result"]["rows"][0]
    at.checkbox(key=f"find_pick_{row['contact_id']}").set_value(True).run(timeout=60)
    at.button(key="find_export").click().run(timeout=60)
    _ok(at)
    assert "Something went wrong" not in _text(at)
    assert "Wrote 1 rows to" in _text(at)
    assert at.get("download_button")
    files = list((tmp_path / "runs" / "exports").glob("*.csv"))
    assert len(files) == 1
    assert "synthetic-data" in files[0].name
    text = files[0].read_text(encoding="utf-8")
    assert text.splitlines()[0] == "Synthetic data. These records are not real people or companies."
    assert row["name"] in text


def test_write_intro_email_opens_draft_with_the_contact(monkeypatch, tmp_path):
    at = _applied_owner(monkeypatch, tmp_path)
    row = at.session_state["find_result"]["rows"][0]
    at.checkbox(key=f"find_pick_{row['contact_id']}").set_value(True).run(timeout=60)
    at.button(key="find_write_intro").click().run(timeout=60)
    _ok(at)
    assert at.session_state["step"] == "run"
    text = _text(at)
    assert row["name"] in text
    current = (tmp_path / "runs" / "current_search.json").read_text(encoding="utf-8")
    assert row["contact_id"] in current
    assert row["name"] in current


def test_saved_search_appears_on_previous_searches(monkeypatch, tmp_path):
    at = _applied_owner(monkeypatch, tmp_path)
    at.text_input(key="find_saved_name").set_value("Owners").run(timeout=60)
    at.button(key="find_save_search").click().run(timeout=60)
    _ok(at)
    at.button(key="nav_shortlist").click().run(timeout=60)
    _ok(at)
    text = _text(at)
    assert "Owners" in text
    assert "No previous results." in text


def _applied_owner(monkeypatch, tmp_path):
    at = _open(monkeypatch, tmp_path)
    at.multiselect(key="find_seniority").set_value(["Owner"]).run(timeout=60)
    at.button(key="find_apply").click().run(timeout=60)
    _ok(at)
    return at


def _open(monkeypatch, tmp_path):
    monkeypatch.setenv("LEADGEN_DATA_ROOT", str(tmp_path))
    monkeypatch.delenv("LEADGEN_KILL_SWITCH", raising=False)
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run(timeout=60)
    _ok(at)
    return at


def _ok(at) -> None:
    assert list(at.exception) == [], list(at.exception)


def _text(at) -> str:
    chunks = []
    for name in (
        "markdown",
        "header",
        "subheader",
        "caption",
        "error",
        "info",
        "warning",
        "text",
        "button",
        "checkbox",
    ):
        block = getattr(at, name, None)
        if not block:
            continue
        for item in block:
            value = getattr(item, "value", None) or getattr(item, "label", None)
            if value:
                chunks.append(str(value))
    return "\n".join(chunks)
