"""Add seeded Apollo-style search fields to the synthetic Arizona CSVs.

Existing ids, names, and values stay as they are. The same seed writes the same file.
"""

from __future__ import annotations

import csv
import random
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from leadgen.az_schema import check_directory, load_field_config, time_zone_for

FOLDER = Path(__file__).resolve().parent
COMPANY_NEW = ("time_zone",)
CONTACT_NEW = ("seniority", "department", "email_status", "time_zone", "last_verified")


def main(folder: Path | None = None, config_path: Path | None = None) -> int:
    base = Path(folder) if folder is not None else FOLDER
    config = load_field_config(config_path)
    companies = _read(base / "companies.csv")
    contacts = _read(base / "contacts.csv")
    company_fields = _base_fields(companies, COMPANY_NEW)
    contact_fields = _base_fields(contacts, CONTACT_NEW)
    rng = random.Random(int(config["seed"]))
    zones = {}
    for row in companies:
        row["time_zone"] = time_zone_for(row.get("state", ""), row.get("city", ""), config)
        zones[row["company_id"]] = row["time_zone"]
    shares = config["email_status_shares"]
    statuses = list(shares)
    weights = [float(shares[name]) for name in statuses]
    as_of = date.fromisoformat(str(config["as_of"]))
    days_back = int(config["last_verified_days_back"])
    titles = config.get("titles") or {}
    fallback = config.get("role_fallback") or {}
    for row in contacts:
        mapped = titles.get(str(row.get("title") or "").strip()) or fallback.get(
            str(row.get("contact_role") or "").strip()
        )
        if not mapped:
            raise SystemExit(f"No seniority map for {row.get('contact_id')}.")
        row["seniority"] = mapped["seniority"]
        row["department"] = mapped["department"]
        email = str(row.get("email") or "").strip()
        if not email:
            row["email_status"] = "No email"
        else:
            row["email_status"] = rng.choices(statuses, weights=weights, k=1)[0]
        company_id = row["company_id"]
        if company_id not in zones:
            raise SystemExit(f"Contact {row.get('contact_id')} has no company {company_id}.")
        row["time_zone"] = zones[company_id]
        row["last_verified"] = (as_of - timedelta(days=rng.randint(0, days_back))).isoformat()
    _write(base / "companies.csv", companies, company_fields + list(COMPANY_NEW))
    _write(base / "contacts.csv", contacts, contact_fields + list(CONTACT_NEW))
    check_directory(base, config)
    print(f"{len(companies)} companies, {len(contacts)} contacts")
    return 0


def _read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _base_fields(rows: list[dict], new_fields: tuple[str, ...]) -> list[str]:
    if not rows:
        raise SystemExit("CSV has no rows.")
    return [name for name in rows[0] if name not in new_fields]


def _write(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    raise SystemExit(main())
