"""The 2021 snapshot XML converter (eval/benchmark/snapshot.py), on an invented record."""

from datetime import date

from eval.benchmark.snapshot import enum, parse_xml, phases
from ingest.criteria import split_criteria

XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<clinical_study rank="1">
  <id_info><nct_id>NCT09999998</nct_id></id_info>
  <brief_title>Invented Heart Study</brief_title>
  <overall_status>Active, not recruiting</overall_status>
  <last_update_posted type="Actual">April 26, 2021</last_update_posted>
  <phase>Phase 1/Phase 2</phase>
  <study_type>Observational [Patient Registry]</study_type>
  <condition>Heart Failure</condition>
  <condition>Cardiomyopathy</condition>
  <eligibility>
    <criteria>
      <textblock>
        Inclusion Criteria:

          -  LVEF &lt;= 40%

               -  by echocardiogram

        Exclusion Criteria:

          -  Pregnancy
      </textblock>
    </criteria>
    <gender>All</gender>
    <minimum_age>18 Years</minimum_age>
    <maximum_age>N/A</maximum_age>
    <healthy_volunteers>No</healthy_volunteers>
  </eligibility>
  <overall_contact><last_name>Should Never Be Read</last_name></overall_contact>
  <location><facility><name>A</name></facility></location>
</clinical_study>
"""


def test_parse_xml_maps_to_stage_1_fields() -> None:
    t = parse_xml(XML)
    assert t.nct_id == "NCT09999998"
    assert t.title == "Invented Heart Study"
    assert t.conditions == ("Heart Failure", "Cardiomyopathy")
    assert t.phases == ("PHASE1", "PHASE2")
    assert t.overall_status == "ACTIVE_NOT_RECRUITING"
    assert t.study_type == "OBSERVATIONAL"
    assert (t.min_age_years, t.max_age_years, t.sex) == (18.0, None, "ALL")
    assert t.healthy_volunteers is False
    assert t.last_update_date == date(2021, 4, 26)
    assert t.locations == ()
    assert "Should Never Be Read" not in repr(t)


def test_snapshot_criteria_split_with_exact_offsets() -> None:
    t = parse_xml(XML)
    rules = split_criteria(t.nct_id, t.criteria_text)
    assert [(r.section, r.depth, r.text) for r in rules] == [
        ("inclusion", 0, "LVEF <= 40%"),
        ("inclusion", 1, "by echocardiogram"),
        ("exclusion", 0, "Pregnancy"),
    ]
    assert all(t.criteria_text[r.start : r.end] == r.text for r in rules)


def test_enum_and_phase_spellings() -> None:
    assert enum("Unknown status") == "UNKNOWN"
    assert enum("Not yet recruiting") == "NOT_YET_RECRUITING"
    assert enum("Expanded Access") == "EXPANDED_ACCESS"
    assert phases("N/A") == ("NA",)
    assert phases("Early Phase 1") == ("EARLY_PHASE1",)
