"""One validated filter object for People and Companies search."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from leadgen.az_schema import load_field_config
from leadgen.industry import BANDS, BAND_IDS, labels_for, suggest

View = Literal["people", "companies"]
PAGE_SIZES = (25, 50, 100)
CITIES = ("Phoenix", "Tucson", "Mesa", "Scottsdale", "Tempe", "Flagstaff")
SIZE_LABELS = {band.label: band.id for band in BANDS}
SIZE_IDS = set(BAND_IDS)


class FilterError(ValueError):
    """A filter value is missing from the allowed list."""


class LeadFilter(BaseModel):
    """UI, saved searches, and the logbook all use this object."""

    model_config = ConfigDict(extra="forbid")

    view: View = "people"
    keyword: str = ""
    job_titles: list[str] = Field(default_factory=list)
    seniority: list[str] = Field(default_factory=list)
    department: list[str] = Field(default_factory=list)
    industry: list[str] = Field(default_factory=list)
    size_bands: list[str] = Field(default_factory=list)
    cities: list[str] = Field(default_factory=list)
    time_zones: list[str] = Field(default_factory=list)
    email_status: list[str] = Field(default_factory=list)
    saved_lists: list[str] = Field(default_factory=list)
    revenue_min: int | None = None
    revenue_max: int | None = None
    verified_after: date | None = None
    verified_before: date | None = None
    page: int = 1
    page_size: int = 25

    @field_validator(
        "job_titles",
        "seniority",
        "department",
        "industry",
        "size_bands",
        "cities",
        "time_zones",
        "email_status",
        "saved_lists",
        mode="before",
    )
    @classmethod
    def _as_list(cls, value):
        if value is None:
            return []
        if isinstance(value, str):
            text = value.strip()
            return [text] if text else []
        return [str(item).strip() for item in value if str(item).strip()]

    @field_validator("keyword", mode="before")
    @classmethod
    def _keyword(cls, value):
        return str(value or "").strip()

    @field_validator("verified_after", "verified_before", mode="before")
    @classmethod
    def _verified_date(cls, value):
        if value is None or value == "":
            return None
        if isinstance(value, date):
            return value
        text = str(value).strip()
        if not text:
            return None
        try:
            return date.fromisoformat(text)
        except ValueError as exc:
            raise FilterError("Last verified must be a date such as 2026-01-22.") from exc

    def __init__(self, **data):
        try:
            super().__init__(**data)
        except ValidationError as exc:
            raise FilterError(_plain_error(exc)) from exc
        _validate_closed(self)

    @classmethod
    def model_validate(cls, obj, *args, **kwargs):
        try:
            parsed = super().model_validate(obj, *args, **kwargs)
        except ValidationError as exc:
            raise FilterError(_plain_error(exc)) from exc
        _validate_closed(parsed)
        return parsed

    def as_log_dict(self) -> dict:
        return self.model_dump(mode="json")


def parse_filter(filters: "LeadFilter | dict | None" = None) -> LeadFilter:
    if isinstance(filters, LeadFilter):
        _validate_closed(filters)
        return filters
    return LeadFilter.model_validate(filters or {})


def _validate_closed(chosen: LeadFilter) -> None:
    allowed = load_field_config()["allowed"]
    _closed("seniority", chosen.seniority, allowed["seniority"])
    _closed("department", chosen.department, allowed["department"])
    _closed("email status", chosen.email_status, allowed["email_status"])
    _closed("time zone", chosen.time_zones, allowed["time_zone"])
    _closed("city", chosen.cities, CITIES, fold=True)
    chosen.size_bands = [_size_band(item) for item in chosen.size_bands]
    chosen.industry = [_industry(item) for item in chosen.industry]
    chosen.cities = [_city(item) for item in chosen.cities]
    if chosen.page < 1:
        raise FilterError("Page must be 1 or higher.")
    if chosen.page_size not in PAGE_SIZES:
        raise FilterError("Page size must be 25, 50, or 100.")
    if chosen.revenue_min is not None and chosen.revenue_min < 0:
        raise FilterError("Revenue minimum cannot be below 0.")
    if chosen.revenue_max is not None and chosen.revenue_max < 0:
        raise FilterError("Revenue maximum cannot be below 0.")
    if (
        chosen.revenue_min is not None
        and chosen.revenue_max is not None
        and chosen.revenue_min > chosen.revenue_max
    ):
        raise FilterError("Revenue minimum cannot be above the maximum.")
    if (
        chosen.verified_after is not None
        and chosen.verified_before is not None
        and chosen.verified_after > chosen.verified_before
    ):
        raise FilterError("Last verified start cannot be after the end.")


def _plain_error(exc: ValidationError) -> str:
    for err in exc.errors():
        inner = (err.get("ctx") or {}).get("error")
        if isinstance(inner, FilterError):
            return str(inner)
        msg = str(err.get("msg") or "")
        if msg.startswith("Value error, "):
            return msg[len("Value error, ") :]
        if msg:
            return msg
    return "The filter is not valid."


def _closed(label: str, values: list[str], allowed, fold: bool = False) -> None:
    allowed_set = {str(item).casefold() if fold else str(item) for item in allowed}
    for value in values:
        key = value.casefold() if fold else value
        if key not in allowed_set:
            raise FilterError(f"Unknown {label}: {value}.")


def _size_band(value: str) -> str:
    if value in SIZE_IDS:
        return value
    mapped = SIZE_LABELS.get(value)
    if mapped:
        return mapped
    dashed = value.replace("-", "–")
    mapped = SIZE_LABELS.get(dashed)
    if mapped:
        return mapped
    known = ", ".join(labels_for(list(BAND_IDS)))
    raise FilterError(f"Unknown size band: {value}. Use {known}.")


def _city(value: str) -> str:
    for city in CITIES:
        if city.casefold() == value.casefold():
            return city
    raise FilterError(f"Unknown city: {value}.")


def _industry(value: str) -> str:
    matches = [match for match in suggest(value) if match.confident]
    if not matches:
        raise FilterError(f"Unknown industry: {value}.")
    return matches[0].code
