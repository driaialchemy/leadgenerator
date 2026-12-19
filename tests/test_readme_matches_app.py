"""README headings, retired names, and model names must match the running app."""

import re

from streamlit.testing.v1 import AppTest

from leadgen.llm import _DEFAULTS, role_config
from leadgen.paths import repo_root

ROOT = repo_root()
APP = ROOT / "src" / "leadgen" / "app.py"
README = ROOT / "README.md"
STEPS = ("search", "shortlist", "run", "review", "outbox", "logbook", "settings")
REMOVED = (
    "Acme Plumbing",
    "SAM.gov",
    "EDGAR",
    "permits",
    "shortlist",
    "red-team",
    "b2b_services",
)
MODEL_RE = re.compile(r"\b(?:gemini|claude|gpt)-[A-Za-z0-9._-]+\b")
FIND_SEARCH_NAMES = (
    "People",
    "Companies",
    "Keyword",
    "Job title",
    "Seniority",
    "Department",
    "Lists",
    "More filters",
    "Email status",
    "Revenue minimum",
    "Revenue maximum",
    "Last verified",
    "Apply filters",
    "chips",
    "Add to list",
    "Save search",
    "Export CSV",
    "Write intro email",
    "Saved searches",
)


def test_readme_has_every_step_and_settings_heading(monkeypatch, tmp_path):
    readme = README.read_text(encoding="utf-8")
    headings = _rendered_headings(monkeypatch, tmp_path)
    missing = [heading for heading in headings if heading not in readme]
    assert headings, "the app rendered no headings"
    assert not missing, missing


def test_readme_omits_removed_features_unless_the_page_still_shows_them(monkeypatch, tmp_path):
    readme = README.read_text(encoding="utf-8")
    shown = _rendered_text(monkeypatch, tmp_path)
    leftover = []
    for name in REMOVED:
        if name.casefold() not in readme.casefold():
            continue
        if name.casefold() not in shown.casefold():
            leftover.append(name)
    assert not leftover, leftover


def test_readme_names_the_new_find_filters_and_screen_sections():
    readme = README.read_text(encoding="utf-8")
    missing = [name for name in FIND_SEARCH_NAMES if name not in readme]
    assert not missing, missing


def test_readme_model_names_match_config():
    readme = README.read_text(encoding="utf-8")
    configured = {role_config(role)[1] for role in _DEFAULTS}
    named = set(MODEL_RE.findall(readme))
    assert named, "README names no model"
    extra = sorted(named - configured)
    assert not extra, extra
    missing = sorted(configured - named)
    assert not missing, missing


def _rendered_headings(monkeypatch, tmp_path) -> list[str]:
    at = _open(monkeypatch, tmp_path)
    found = []
    for step in STEPS:
        at.session_state["step"] = step
        at.run(timeout=60)
        assert list(at.exception) == [], (step, list(at.exception))
        for block in list(at.header) + list(at.subheader):
            value = str(getattr(block, "value", "") or "")
            if value and value not in found:
                found.append(value)
    wanted = []
    for heading in found:
        if heading in {
            "Find",
            "Previous Searches",
            "Draft",
            "Review",
            "Send",
            "Logbook",
            "Settings",
            "Your details",
            "Connections",
        }:
            wanted.append(heading)
    return wanted


def _rendered_text(monkeypatch, tmp_path) -> str:
    at = _open(monkeypatch, tmp_path)
    chunks = []
    for step in STEPS:
        at.session_state["step"] = step
        at.run(timeout=60)
        assert list(at.exception) == [], (step, list(at.exception))
        chunks.append(_text(at))
    return "\n".join(chunks)


def _open(monkeypatch, tmp_path):
    monkeypatch.setenv("LEADGEN_DATA_ROOT", str(tmp_path))
    monkeypatch.delenv("LEADGEN_KILL_SWITCH", raising=False)
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run(timeout=60)
    assert list(at.exception) == [], list(at.exception)
    return at


def _text(at) -> str:
    chunks = []
    for name in (
        "markdown",
        "header",
        "subheader",
        "code",
        "error",
        "success",
        "info",
        "warning",
        "caption",
        "text",
        "button",
        "checkbox",
        "text_input",
        "multiselect",
        "selectbox",
    ):
        block = getattr(at, name, None)
        if not block:
            continue
        for item in block:
            value = getattr(item, "value", None) or getattr(item, "label", None)
            if value:
                chunks.append(str(value))
    return "\n".join(chunks)
