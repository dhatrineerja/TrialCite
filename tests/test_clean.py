"""Tests for the cleaned text form and its map back to the original."""

from ingest.clean import clean


def test_markdown_escapes_are_removed() -> None:
    c = clean(r"Age \>18 and \<70 \[see table\]")
    assert c.text == "Age >18 and <70 [see table]"


def test_repeatedly_encoded_entities_are_decoded() -> None:
    c = clean(r"ER/PR\&amp;amp;amp;lt; 10% and \&amp;gt;20%")
    assert c.text == "ER/PR< 10% and >20%"


def test_plain_text_is_unchanged() -> None:
    s = "Female ≥ 18 years; ECOG 0-1."
    c = clean(s)
    assert c.text == s
    assert c.to_original(0, len(s)) == (0, len(s))


def test_spans_map_back_to_the_original() -> None:
    original = r"creatinine clearance \&amp;amp;gt;50 mL/min"
    c = clean(original)
    i = c.text.index(">50")
    start, end = c.to_original(i, i + 3)
    assert original[start:end] == r"\&amp;amp;gt;50"
    j = c.text.index("mL/min")
    s2, e2 = c.to_original(j, j + 6)
    assert original[s2:e2] == "mL/min"


def test_lone_ampersands_and_unknown_entities_stay() -> None:
    assert clean("A & B &notanentity; C").text == "A & B &notanentity; C"
