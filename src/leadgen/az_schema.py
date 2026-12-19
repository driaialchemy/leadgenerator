"""Reject missing or unknown values in the synthetic Arizona search fields."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import yaml

from leadgen.paths import repo_root

CONFIG_PATH = Path("config") / "az_directory_fields.yaml"
DATA_FOLDER = Path("sample_data") / "az_companies"


class SchemaError(ValueError):
    """A new directory field is missing or holds a value that is not allowed."""


def load_field_config(path: Path | None = None) -> dict:
    file = Path(path) if path is not None else repo_root() / CONFIG_PATH
    data = yaml.safe_load(file.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SchemaError("Field config must be a mapping.")
    return data


def time_zone_for(state: str, city: str, config: dict | None = None) -> str:
    cfg = config if config is not None else load_field_config()
    zones = cfg.get("time_zones") or {}
    by_city = zones.get(str(state).strip()) or {}
    zone = by_city.get(str(city).strip())
    if not zone:
        raise SchemaError(f"No time zone for {city!r}, {state!r}.")
    return str(zone)


def check_directory(folder: Path | None = None, config: dict | None = None) -> None:
    """Raise SchemaError when a new field is missing or not allowed."""
    cfg = config if config is not None else load_field_config()
    base = Path(folder) if folder is not None else repo_root() / DATA_FOLDER
    companies = _read(base / "companies.csv")
    contacts = _read(base / "contacts.csv")
    company_fields = list(cfg["company_fields"])
    contact_fields = list(cfg["contact_fields"])
    allowed = cfg["allowed"]
    zones = {}
    for row in companies:
        _require(row, company_fields, "companies.csv", row.get("company_id", ""))
        zone = str(row["time_zone"]).strip()
        if zone not in allowed["time_zone"]:
            raise SchemaError(f"Unknown company time_zone {zone!r}.")
        expected = time_zone_for(row.get("state", ""), row.get("city", ""), cfg)
        if zone != expected:
            raise SchemaError(
                f"Company {row.get('company_id')} time_zone {zone!r} does not match {expected!r}."
            )
        zones[row["company_id"]] = zone
    for row in contacts:
        ident = row.get("contact_id", "")
        _require(row, contact_fields, "contacts.csv", ident)
        seniority = str(row["seniority"]).strip()
        department = str(row["department"]).strip()
        status = str(row["email_status"]).strip()
        zone = str(row["time_zone"]).strip()
        verified = str(row["last_verified"]).strip()
        if seniority not in allowed["seniority"]:
            raise SchemaError(f"Unknown seniority {seniority!r} on {ident}.")
        if department not in allowed["department"]:
            raise SchemaError(f"Unknown department {department!r} on {ident}.")
        if status not in allowed["email_status"]:
            raise SchemaError(f"Unknown email_status {status!r} on {ident}.")
        if zone not in allowed["time_zone"]:
            raise SchemaError(f"Unknown contact time_zone {zone!r} on {ident}.")
        try:
            date.fromisoformat(verified)
        except ValueError as exc:
            raise SchemaError(f"Bad last_verified {verified!r} on {ident}.") from exc
        email = str(row.get("email") or "").strip()
        if status == "No email" and email:
            raise SchemaError(f"{ident} is No email but still has an email.")
        if email and status == "No email":
            raise SchemaError(f"{ident} has an email and status No email.")
        if not email and status != "No email":
            raise SchemaError(f"{ident} has a blank email and status {status!r}.")
        if status == "Verified" and not email:
            raise SchemaError(f"{ident} is Verified but has no email.")
        if status in {"Bounced", "No email"} and status == "Verified":
            raise SchemaError(f"{ident} is {status} and Verified.")
        company_id = row.get("company_id", "")
        if company_id not in zones:
            raise SchemaError(f"{ident} names unknown company {company_id}.")
        if zone != zones[company_id]:
            raise SchemaError(f"{ident} time_zone does not match company {company_id}.")


def _require(row: dict, fields: list[str], filename: str, ident: str) -> None:
    for field in fields:
        if field not in row or str(row.get(field) or "").strip() == "":
            raise SchemaError(f"Missing {field} on {filename} {ident}.")


def _read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))
