"""Turn a ClinicalTrials.gov API v2 study into the record TrialCite stores.

Contact names, emails and phone numbers are never copied: ``centralContacts``,
``overallOfficials`` and each location's ``contacts`` are ignored
(ClinicalTrials.gov terms; DATA.md, Section 1).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

_AGE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(year|month|week|day|hour|minute)s?\s*$", re.I)
_UNIT_YEARS = {
    "year": 1.0,
    "month": 1 / 12,
    "week": 7 / 365.25,
    "day": 1 / 365.25,
    "hour": 1 / (365.25 * 24),
    "minute": 1 / (365.25 * 24 * 60),
}


@dataclass(frozen=True)
class Location:
    facility: str | None
    city: str | None
    state: str | None
    zip: str | None
    country: str | None
    status: str | None
    lat: float | None
    lon: float | None


@dataclass(frozen=True)
class Trial:
    nct_id: str
    title: str
    conditions: tuple[str, ...]
    phases: tuple[str, ...]
    overall_status: str
    study_type: str | None
    min_age_years: float | None
    max_age_years: float | None
    sex: str | None
    healthy_volunteers: bool | None
    std_ages: tuple[str, ...]
    last_update_date: date | None
    criteria_text: str
    locations: tuple[Location, ...]

    @property
    def content_hash(self) -> str:
        """Hash of everything stored, used to skip unchanged trials on re-runs."""
        payload = asdict(self)
        payload["last_update_date"] = str(self.last_update_date)
        blob = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode()).hexdigest()


def parse_age(value: str | None) -> float | None:
    """'18 Years' -> 18.0, '6 Months' -> 0.5. Missing or unreadable -> None."""
    if not value:
        return None
    m = _AGE.match(value)
    if m is None:
        return None
    return round(float(m.group(1)) * _UNIT_YEARS[m.group(2).lower()], 4)


def _date(value: str | None) -> date | None:
    if not value:
        return None
    parts = value.split("-")
    try:
        if len(parts) == 3:
            return date.fromisoformat(value)
        if len(parts) == 2:  # "2026-09" -> first of the month
            return date(int(parts[0]), int(parts[1]), 1)
    except ValueError:
        return None
    return None


def _opt_str(d: dict[str, Any], key: str) -> str | None:
    v = d.get(key)
    return str(v) if v not in (None, "") else None


def _location(loc: dict[str, Any]) -> Location:
    geo = loc.get("geoPoint") or {}
    lat, lon = geo.get("lat"), geo.get("lon")
    return Location(
        facility=_opt_str(loc, "facility"),
        city=_opt_str(loc, "city"),
        state=_opt_str(loc, "state"),
        zip=_opt_str(loc, "zip"),
        country=_opt_str(loc, "country"),
        status=_opt_str(loc, "status"),
        lat=float(lat) if lat is not None else None,
        lon=float(lon) if lon is not None else None,
    )


def parse_study(study: dict[str, Any]) -> Trial:
    """Build a Trial from one element of the API's ``studies`` list."""
    p = study["protocolSection"]
    ident = p["identificationModule"]
    status = p.get("statusModule", {})
    conds = p.get("conditionsModule", {})
    design = p.get("designModule", {})
    elig = p.get("eligibilityModule", {})
    locs = p.get("contactsLocationsModule", {}).get("locations", [])
    return Trial(
        nct_id=ident["nctId"],
        title=ident.get("briefTitle") or ident.get("officialTitle") or "",
        conditions=tuple(conds.get("conditions", [])),
        phases=tuple(design.get("phases", [])),
        overall_status=status.get("overallStatus", "UNKNOWN"),
        study_type=design.get("studyType"),
        min_age_years=parse_age(elig.get("minimumAge")),
        max_age_years=parse_age(elig.get("maximumAge")),
        sex=elig.get("sex"),
        healthy_volunteers=elig.get("healthyVolunteers"),
        std_ages=tuple(elig.get("stdAges", [])),
        last_update_date=_date(status.get("lastUpdatePostDateStruct", {}).get("date")),
        criteria_text=elig.get("eligibilityCriteria", "") or "",
        locations=tuple(_location(loc) for loc in locs),
    )
