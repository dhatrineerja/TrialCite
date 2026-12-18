"""Tests for turning an API study into a Trial. The study below is invented."""

import json
from datetime import date
from typing import Any

from ingest.parse import parse_age, parse_study


def make_study() -> dict[str, Any]:
    return {
        "protocolSection": {
            "identificationModule": {"nctId": "NCT09999999", "briefTitle": "A Test Study"},
            "statusModule": {
                "overallStatus": "RECRUITING",
                "lastUpdatePostDateStruct": {"date": "2026-11-30", "type": "ACTUAL"},
            },
            "conditionsModule": {"conditions": ["Breast Cancer", "HER2-positive"]},
            "designModule": {"studyType": "INTERVENTIONAL", "phases": ["PHASE2"]},
            "eligibilityModule": {
                "eligibilityCriteria": "Inclusion Criteria:\n* Age >= 18\n",
                "healthyVolunteers": False,
                "sex": "FEMALE",
                "minimumAge": "18 Years",
                "maximumAge": "6 Months",
                "stdAges": ["ADULT"],
            },
            "contactsLocationsModule": {
                "centralContacts": [
                    {"name": "Dr Example", "email": "example@example.org", "phone": "555-0100"}
                ],
                "overallOfficials": [{"name": "Prof Example"}],
                "locations": [
                    {
                        "facility": "Example Hospital",
                        "city": "Springfield",
                        "country": "United States",
                        "status": "RECRUITING",
                        "contacts": [{"name": "Site Contact", "email": "site@example.org"}],
                        "geoPoint": {"lat": 41.8, "lon": -87.6},
                    },
                    {"facility": "No Geo Clinic", "country": "Canada"},
                ],
            },
        }
    }


def test_parse_study_fields() -> None:
    t = parse_study(make_study())
    assert t.nct_id == "NCT09999999"
    assert t.conditions == ("Breast Cancer", "HER2-positive")
    assert t.phases == ("PHASE2",)
    assert t.min_age_years == 18.0
    assert t.max_age_years == 0.5
    assert t.sex == "FEMALE"
    assert t.last_update_date == date(2026, 11, 30)
    assert t.locations[0].lat == 41.8
    assert t.locations[1].lat is None


def test_contacts_are_never_kept() -> None:
    t = parse_study(make_study())
    blob = json.dumps(t.__dict__, default=str)
    for leaked in ("example@example.org", "555-0100", "Dr Example", "Site Contact", "Prof Example"):
        assert leaked not in blob


def test_content_hash_changes_with_content() -> None:
    a = parse_study(make_study())
    study = make_study()
    study["protocolSection"]["eligibilityModule"]["eligibilityCriteria"] += "* Consent\n"
    b = parse_study(study)
    assert a.content_hash == parse_study(make_study()).content_hash
    assert a.content_hash != b.content_hash


def test_missing_modules_are_tolerated() -> None:
    t = parse_study({"protocolSection": {"identificationModule": {"nctId": "NCT01"}}})
    assert t.criteria_text == ""
    assert t.locations == ()
    assert t.overall_status == "UNKNOWN"


def test_parse_age() -> None:
    assert parse_age("18 Years") == 18.0
    assert parse_age("1 Year") == 1.0
    assert parse_age("26 Weeks") == round(26 * 7 / 365.25, 4)
    assert parse_age("N/A") is None
    assert parse_age(None) is None
