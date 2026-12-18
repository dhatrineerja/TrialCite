"""Read the 2021 ClinicalTrials.gov snapshot (old public.xsd XML) into Stage 1 Trial records.

Same fields as ingest.parse.parse_study, so the same rule splitter, chunking and
embeddings apply (ADR-0010). Contacts are never read. Site locations are left out:
the benchmark runs with the distance filter off, and the snapshot has no coordinates.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path

from ingest.parse import Trial, parse_age

_NCT_FILE = re.compile(r"(NCT\d{8})\.xml$")


def _text(root: ET.Element, path: str) -> str | None:
    el = root.find(path)
    if el is None or el.text is None:
        return None
    t = el.text.strip()
    return t or None


def enum(value: str | None) -> str | None:
    """'Active, not recruiting' -> 'ACTIVE_NOT_RECRUITING' (the API v2 spelling)."""
    if value is None:
        return None
    v = re.sub(r"\[.*?\]", "", value).strip()
    v = re.sub(r"[^A-Za-z0-9]+", "_", v).strip("_").upper()
    return {"UNKNOWN_STATUS": "UNKNOWN", "N_A": "NA"}.get(v, v)


def phases(value: str | None) -> tuple[str, ...]:
    """'Phase 1/Phase 2' -> ('PHASE1', 'PHASE2'); 'N/A' -> ('NA',)."""
    if value is None:
        return ()
    if value.strip().upper() == "N/A":
        return ("NA",)
    return tuple(
        p.strip().upper().replace("EARLY PHASE ", "EARLY_PHASE").replace(" ", "")
        for p in value.split("/")
        if p.strip()
    )


def _date(value: str | None) -> date | None:
    if value is None:
        return None
    for fmt in ("%B %d, %Y", "%B %Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def parse_xml(data: bytes) -> Trial:
    root = ET.fromstring(data)
    nct = _text(root, "id_info/nct_id")
    if nct is None:
        raise ValueError("no nct_id")
    hv = _text(root, "eligibility/healthy_volunteers")
    sex = _text(root, "eligibility/gender")
    return Trial(
        nct_id=nct,
        title=_text(root, "brief_title") or _text(root, "official_title") or "",
        conditions=tuple(c.text.strip() for c in root.findall("condition") if c.text),
        phases=phases(_text(root, "phase")),
        overall_status=enum(_text(root, "overall_status")) or "UNKNOWN",
        study_type=enum(_text(root, "study_type")),
        min_age_years=parse_age(_text(root, "eligibility/minimum_age")),
        max_age_years=parse_age(_text(root, "eligibility/maximum_age")),
        sex=sex.upper() if sex else None,
        healthy_volunteers=None if hv is None else hv.lower().startswith("accepts"),
        std_ages=(),
        last_update_date=_date(_text(root, "last_update_posted")),
        # Kept exactly as published; quotes are checked against offsets into this text.
        criteria_text=root.findtext("eligibility/criteria/textblock") or "",
        locations=(),
    )


def iter_zip(path: Path) -> Iterator[tuple[str, bytes]]:
    """(member name, XML bytes) for every trial file in one corpus zip."""
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if _NCT_FILE.search(name):
                yield name, z.read(name)
