"""Named lead lists, saved searches, and CSV export. Stored under runs/."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from leadgen.flight_recorder import append_event, recorder_path
from leadgen.lead_filter import LeadFilter, parse_filter
from leadgen.llm import current_mode
from leadgen.runs_store import read_json, write_bytes, write_json
from leadgen.schemas import FlightEvent

LISTS_NAME = "lead_lists.json"
SEARCHES_NAME = "saved_searches.json"
EXPORT_CAP = 5000
SYNTHETIC_NOTE = "Synthetic data. These records are not real people or companies."

PEOPLE_HEADERS = (
    ("Contact name", "name"),
    ("Job title", "title"),
    ("Seniority", "seniority"),
    ("Department", "department"),
    ("Email", "email"),
    ("Email status", "email_status"),
    ("Company", "company"),
    ("City", "city"),
    ("Industry", "industry"),
    ("NAICS", "naics"),
    ("Employees", "employees"),
    ("Size band", "size_band"),
    ("Revenue", "revenue"),
    ("Time zone", "time_zone"),
    ("Score", "score"),
    ("Fit", "fit"),
)
COMPANY_HEADERS = (
    ("Company", "company"),
    ("City", "city"),
    ("Industry", "industry"),
    ("NAICS", "naics"),
    ("Employees", "employees"),
    ("Size band", "size_band"),
    ("Revenue", "revenue"),
    ("Time zone", "time_zone"),
    ("Contact name", "contact_name"),
    ("Job title", "contact_title"),
    ("Score", "score"),
    ("Fit", "fit"),
)


class ListError(ValueError):
    """A list or saved search could not be changed."""


def lists_path(root: Path) -> Path:
    return Path(root) / "runs" / LISTS_NAME


def searches_path(root: Path) -> Path:
    return Path(root) / "runs" / SEARCHES_NAME


def exports_dir(root: Path) -> Path:
    return Path(root) / "runs" / "exports"


def load_lists(root: Path) -> list[dict]:
    data = read_json(lists_path(root), [])
    if not isinstance(data, list):
        return []
    return [item for item in data if isinstance(item, dict) and item.get("id") and item.get("name")]


def load_saved_searches(root: Path) -> list[dict]:
    data = read_json(searches_path(root), [])
    if not isinstance(data, list):
        return []
    return [item for item in data if isinstance(item, dict) and item.get("name") and item.get("filters")]


def list_names(root: Path) -> list[str]:
    return [item["name"] for item in load_lists(root)]


def find_list(root: Path, name: str) -> dict:
    wanted = str(name or "").strip()
    for item in load_lists(root):
        if item["name"].casefold() == wanted.casefold():
            return item
    raise ListError(f"Unknown list: {wanted}.")


def create_list(root: Path, name: str, view: str) -> dict:
    clean = _name(name)
    if view not in {"people", "companies"}:
        raise ListError("A list is for people or companies.")
    rows = load_lists(root)
    _unique(rows, clean)
    item = {"id": str(uuid4()), "name": clean, "view": view, "members": []}
    rows.append(item)
    write_json(lists_path(root), rows)
    _log(root, "list_change", f"Created the {view} list {clean}.")
    return item


def rename_list(root: Path, name: str, new_name: str) -> dict:
    clean = _name(new_name)
    rows = load_lists(root)
    current = _find(rows, name)
    if current["name"].casefold() != clean.casefold():
        _unique(rows, clean)
    old = current["name"]
    current["name"] = clean
    write_json(lists_path(root), rows)
    _log(root, "list_change", f"Renamed the list {old} to {clean}.")
    return current


def delete_list(root: Path, name: str) -> None:
    rows = load_lists(root)
    current = _find(rows, name)
    kept = [item for item in rows if item["id"] != current["id"]]
    write_json(lists_path(root), kept)
    _log(root, "list_change", f"Deleted the list {current['name']}.")


def add_members(root: Path, name: str, rows: list[dict]) -> dict:
    current_lists = load_lists(root)
    current = _find(current_lists, name)
    seen = set(current.get("members") or [])
    added = 0
    for row in rows:
        member = _member_id(current["view"], row)
        if member and member not in seen:
            seen.add(member)
            current.setdefault("members", []).append(member)
            added += 1
    write_json(lists_path(root), current_lists)
    _log(root, "list_change", f"Added {added} to the list {current['name']}.")
    return current


def remove_members(root: Path, name: str, member_ids: list[str]) -> dict:
    current_lists = load_lists(root)
    current = _find(current_lists, name)
    drop = {str(item) for item in member_ids}
    before = list(current.get("members") or [])
    current["members"] = [item for item in before if item not in drop]
    write_json(lists_path(root), current_lists)
    removed = len(before) - len(current["members"])
    _log(root, "list_change", f"Removed {removed} from the list {current['name']}.")
    return current


def save_search(root: Path, name: str, filters: LeadFilter | dict) -> dict:
    clean = _name(name)
    chosen = parse_filter(filters)
    rows = load_saved_searches(root)
    kept = [item for item in rows if item["name"].casefold() != clean.casefold()]
    item = {"name": clean, "filters": chosen.as_log_dict()}
    kept.append(item)
    write_json(searches_path(root), kept)
    _log(root, "saved_search", f"Saved the search {clean}.")
    return item


def load_saved_search(root: Path, name: str) -> LeadFilter:
    wanted = str(name or "").strip()
    for item in load_saved_searches(root):
        if item["name"].casefold() == wanted.casefold():
            _log(root, "saved_search", f"Loaded the search {item['name']}.")
            return parse_filter(item["filters"])
    raise ListError(f"Unknown saved search: {wanted}.")


def delete_saved_search(root: Path, name: str) -> None:
    wanted = str(name or "").strip()
    rows = load_saved_searches(root)
    kept = [item for item in rows if item["name"].casefold() != wanted.casefold()]
    if len(kept) == len(rows):
        raise ListError(f"Unknown saved search: {wanted}.")
    write_json(searches_path(root), kept)
    _log(root, "saved_search", f"Deleted the saved search {wanted}.")


def export_csv(
    root: Path,
    view: str,
    rows: list[dict],
    label: str = "results",
) -> dict:
    """Write a capped CSV under runs/exports and return the same bytes."""
    if view not in {"people", "companies"}:
        raise ListError("Export is for people or companies.")
    capped = list(rows)[:EXPORT_CAP]
    headers = PEOPLE_HEADERS if view == "people" else COMPANY_HEADERS
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    filename = f"synthetic-data-{view}-{label}-{stamp}.csv"
    path = exports_dir(root) / filename
    payload = _csv_bytes(headers, capped)
    write_bytes(path, payload)
    _log(
        root,
        "export",
        f"Exported {len(capped)} {view} rows to {filename}.",
        record_count=len(capped),
        output_path=str(path),
    )
    return {
        "path": path,
        "filename": filename,
        "bytes": payload,
        "count": len(capped),
        "view": view,
    }


def _csv_bytes(headers: tuple[tuple[str, str], ...], rows: list[dict]) -> bytes:
    buffer = io.StringIO()
    buffer.write(SYNTHETIC_NOTE + "\n")
    writer = csv.writer(buffer)
    writer.writerow([label for label, _key in headers])
    for row in rows:
        writer.writerow([row.get(key, "") for _label, key in headers])
    return buffer.getvalue().encode("utf-8")


def _member_id(view: str, row: dict) -> str:
    if view == "people":
        return str(row.get("contact_id") or "")
    return str(row.get("company_id") or "")


def _name(value: str) -> str:
    clean = str(value or "").strip()
    if not clean:
        raise ListError("A name is required.")
    return clean


def _unique(rows: list[dict], name: str) -> None:
    for item in rows:
        if item["name"].casefold() == name.casefold():
            raise ListError(f"A list named {name} already exists.")


def _find(rows: list[dict], name: str) -> dict:
    wanted = str(name or "").strip()
    for item in rows:
        if item["name"].casefold() == wanted.casefold():
            return item
    raise ListError(f"Unknown list: {wanted}.")


def _log(root: Path, event_type: str, detail: str, **fields) -> None:
    try:
        mode = current_mode()
    except Exception:
        mode = "offline"
    event = FlightEvent(
        event_id=str(uuid4()),
        ts=datetime.now(timezone.utc).isoformat(),
        run_id="lists",
        event_type=event_type,
        actor="lists",
        mode=mode,
        status="ok",
        detail=detail,
        **fields,
    )
    append_event(event, recorder_path(Path(root)))
