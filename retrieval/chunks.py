"""Split a trial into the text chunks that get embedded (ADR-0003).

Each chunk starts with the trial's title and conditions, then holds as many
inclusion (or unspecified) rules as fit. Exclusion rules are never embedded: a
rule like "no prior chemotherapy" would otherwise pull the trial towards a
patient who had chemotherapy.
"""

from __future__ import annotations

from ingest.clean import clean_text

MAX_BODY_CHARS = 1200
MAX_CHUNKS = 6


def header(title: str, conditions: tuple[str, ...]) -> str:
    h = clean_text(title).strip()
    if conditions:
        h += ". Conditions: " + ", ".join(conditions)
    return h


def build_chunks(
    title: str, conditions: tuple[str, ...], rules: tuple[tuple[int, str, str], ...]
) -> list[str]:
    """rules: (ordinal, section, text) in order. Returns at least one chunk."""
    head = header(title, conditions)
    bodies: list[str] = []
    current = ""
    for _, section, text in rules:
        if section == "exclusion":
            continue
        line = " ".join(clean_text(text).split())
        if not line:
            continue
        line = line[:MAX_BODY_CHARS]
        if current and len(current) + 1 + len(line) > MAX_BODY_CHARS:
            bodies.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        bodies.append(current)
    if not bodies:
        return [head]
    return [f"{head}\n{b}" for b in bodies[:MAX_CHUNKS]]
