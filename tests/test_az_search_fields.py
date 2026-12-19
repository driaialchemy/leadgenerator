"""Synthetic Arizona search fields: counts, allowed values, and a stable seed."""

import csv
import hashlib
import importlib.util
import shutil
from pathlib import Path

import pytest

from leadgen.az_schema import SchemaError, check_directory, load_field_config, time_zone_for
from leadgen.paths import repo_root

ROOT = repo_root()
DATA = ROOT / "sample_data" / "az_companies"
SCRIPT = DATA / "add_search_fields.py"
CONTACT_NEW = ("seniority", "department", "email_status", "time_zone", "last_verified")


def test_row_counts_are_unchanged():
    assert _count(DATA / "companies.csv") == 50000
    assert _count(DATA / "contacts.csv") == 150000


def test_every_new_field_has_an_allowed_value():
    config = load_field_config()
    allowed = config["allowed"]
    zones = {}
    with (DATA / "companies.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            zone = row["time_zone"]
            assert zone in allowed["time_zone"]
            assert zone == time_zone_for(row["state"], row["city"], config)
            zones[row["company_id"]] = zone
    with (DATA / "contacts.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            assert row["seniority"] in allowed["seniority"]
            assert row["department"] in allowed["department"]
            assert row["email_status"] in allowed["email_status"]
            assert row["time_zone"] in allowed["time_zone"]
            assert row["last_verified"]
            assert row["time_zone"] == zones[row["company_id"]]
            for field in CONTACT_NEW:
                assert str(row.get(field) or "").strip()


def test_no_email_status_matches_a_blank_email():
    with (DATA / "contacts.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            email = str(row.get("email") or "").strip()
            status = row["email_status"]
            if status == "No email":
                assert email == ""
            if not email:
                assert status == "No email"
            if status in {"Bounced", "No email"}:
                assert status != "Verified"


def test_schema_check_accepts_the_shipped_files():
    check_directory(DATA)


def test_schema_check_rejects_missing_or_unknown_values(tmp_path):
    folder = _copy_tiny(tmp_path)
    check_directory(folder)
    _rewrite(folder / "contacts.csv", "seniority", "")
    with pytest.raises(SchemaError, match="Missing seniority"):
        check_directory(folder)
    folder = _copy_tiny(tmp_path / "unknown")
    _rewrite(folder / "contacts.csv", "email_status", "Guessed")
    with pytest.raises(SchemaError, match="Unknown email_status"):
        check_directory(folder)


def test_same_seed_writes_an_identical_file(tmp_path):
    folder = tmp_path / "az"
    folder.mkdir()
    shutil.copy(DATA / "companies.csv", folder / "companies.csv")
    shutil.copy(DATA / "contacts.csv", folder / "contacts.csv")
    enrich = _enricher()
    enrich.main(folder)
    first = _digest(folder)
    enrich.main(folder)
    second = _digest(folder)
    assert first == second


def _count(path: Path) -> int:
    with path.open(newline="", encoding="utf-8") as handle:
        return sum(1 for _ in csv.DictReader(handle))


def _digest(folder: Path) -> str:
    digest = hashlib.sha256()
    for name in ("companies.csv", "contacts.csv"):
        digest.update((folder / name).read_bytes())
    return digest.hexdigest()


def _enricher():
    spec = importlib.util.spec_from_file_location("add_search_fields", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _copy_tiny(tmp_path: Path) -> Path:
    folder = Path(tmp_path)
    folder.mkdir(parents=True, exist_ok=True)
    companies = [
        {
            "company_id": "AZC-00001",
            "city": "Phoenix",
            "state": "AZ",
            "time_zone": "America/Phoenix",
        }
    ]
    contacts = [
        {
            "contact_id": "CON-000001",
            "company_id": "AZC-00001",
            "email": "luis.richardson@example.example",
            "seniority": "Owner",
            "department": "Executive",
            "email_status": "Verified",
            "time_zone": "America/Phoenix",
            "last_verified": "2026-01-22",
        }
    ]
    _write(folder / "companies.csv", companies)
    _write(folder / "contacts.csv", contacts)
    return folder


def _write(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _rewrite(path: Path, field: str, value: str) -> None:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
        fields = list(rows[0])
    rows[0][field] = value
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
