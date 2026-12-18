"""The citation checker (goal G2: cited or unknown).

A *met* or *not met* verdict survives only if both of its quotes are found:

* ``rule_quote`` in the rule's text (the trial side), and
* ``patient_quote`` in the patient description (the patient side).

Matching is exact after ignoring case, whitespace and markdown/HTML escapes,
with a near-exact fallback for small differences. Anything else becomes
*unknown*, with the reason recorded.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from typing import Literal

from ingest.clean import clean

Verdict = Literal["met", "not_met", "unknown"]
VERDICTS: tuple[Verdict, ...] = ("met", "not_met", "unknown")

# One-for-one character swaps, so lengths (and so offsets) don't change.
_FOLD = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-",
                       "\u2014": "-", "\u2212": "-", "\u00a0": " "})  # fmt: skip
FUZZY_MIN_RATIO = 0.92
FUZZY_MIN_CHARS = 12


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    exact: bool


@dataclass(frozen=True)
class CheckedVerdict:
    verdict: Verdict
    claimed: Verdict
    rule_quote: str | None
    patient_quote: str | None
    rule_span: tuple[int, int] | None  # offsets into the trial's full criteria text
    patient_span: tuple[int, int] | None  # offsets into the patient description
    reason: str
    downgraded: str | None  # why a met/not_met claim became unknown, if it did


def locate(quote: str, text: str) -> Span | None:
    """Find a quote in text, ignoring case and whitespace; near-exact as a fallback."""
    q = quote.translate(_FOLD).strip().strip("\"'").strip()
    if not q:
        return None
    hay = text.translate(_FOLD)
    tokens = q.split()
    pattern = r"\s+".join(re.escape(t) for t in tokens)
    m = re.search(pattern, hay, flags=re.IGNORECASE)
    if m is not None:
        return Span(m.start(), m.end(), exact=True)
    if len(q) < FUZZY_MIN_CHARS:
        return None
    return _fuzzy(" ".join(tokens).lower(), hay)


def _fuzzy(q: str, hay: str) -> Span | None:
    """Best window of hay similar to q, if similar enough."""
    low = hay.lower()
    width = len(q)
    best: tuple[float, int, int] = (0.0, 0, 0)
    sm = difflib.SequenceMatcher(autojunk=False)
    sm.set_seq2(q)
    step = max(1, width // 8)
    for size in {width - width // 10, width, width + width // 10}:
        if size <= 0 or size > len(low):
            continue
        for s in range(0, len(low) - size + 1, step):
            sm.set_seq1(low[s : s + size])
            if sm.real_quick_ratio() < FUZZY_MIN_RATIO or sm.quick_ratio() < FUZZY_MIN_RATIO:
                continue
            r = sm.ratio()
            if r > best[0]:
                best = (r, s, s + size)
    if best[0] >= FUZZY_MIN_RATIO and same_facts(q, low[best[1] : best[2]]):
        return Span(best[1], best[2], exact=False)
    return None


_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_NEGATION = frozenset({"no", "not", "non", "without", "never", "nor", "none", "absence"})


def same_facts(a: str, b: str) -> bool:
    """A near-exact match may differ in spelling, never in numbers or negation.

    "aged 21 or older" must not count as a quote of "aged 18 or older".
    """
    if _NUMBER.findall(a) != _NUMBER.findall(b):
        return False
    words = re.compile(r"[a-z]+")
    neg_a = [w for w in words.findall(a.lower()) if w in _NEGATION]
    neg_b = [w for w in words.findall(b.lower()) if w in _NEGATION]
    return neg_a == neg_b


def check(
    claimed: str,
    rule_quote: str | None,
    patient_quote: str | None,
    reason: str,
    criteria_text: str,
    rule_start: int,
    rule_end: int,
    patient_text: str,
) -> CheckedVerdict:
    """Apply the citation rule to one claimed verdict."""
    verdict: Verdict = claimed if claimed in VERDICTS else "unknown"

    def result(
        final: Verdict,
        rule_span: tuple[int, int] | None = None,
        patient_span: tuple[int, int] | None = None,
        downgraded: str | None = None,
    ) -> CheckedVerdict:
        return CheckedVerdict(
            verdict=final,
            claimed=verdict,
            rule_quote=rule_quote,
            patient_quote=patient_quote,
            rule_span=rule_span,
            patient_span=patient_span,
            reason=reason,
            downgraded=downgraded,
        )

    if verdict == "unknown":
        return result("unknown")

    def unknown(why: str) -> CheckedVerdict:
        return result("unknown", downgraded=why)

    if not rule_quote:
        return unknown("no rule quote")
    if not patient_quote:
        return unknown("no patient quote")
    rule = clean(criteria_text[rule_start:rule_end])
    r = locate(rule_quote, rule.text)
    if r is None:
        return unknown("rule quote not found in the rule")
    p = locate(patient_quote, patient_text)
    if p is None:
        return unknown("patient quote not found in the patient description")
    o_start, o_end = rule.to_original(r.start, r.end)
    return result(verdict, (rule_start + o_start, rule_start + o_end), (p.start, p.end))
