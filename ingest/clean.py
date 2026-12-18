"""A cleaned form of trial text, with a map back to the exact original.

ClinicalTrials.gov text contains markdown escapes (``\\>``, ``\\<``, ``\\[``)
and HTML entities that were encoded several times (``&amp;amp;gt;``). The
cleaned form is easier to read and to match against; the map lets any span
found in the cleaned text be turned back into offsets in the original, which is
what citations point at.
"""

from __future__ import annotations

import html
import html.entities
import re
from dataclasses import dataclass

_ENTITY = re.compile(r"&(?:amp;)*(#\d{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")
_ESCAPABLE = set("\\`*_{}[]()#+-.!<>|~^=&'\"")


@dataclass(frozen=True)
class Cleaned:
    text: str
    starts: tuple[int, ...]  # original index where each cleaned char came from
    ends: tuple[int, ...]  # original index just after the source of each cleaned char

    def to_original(self, start: int, end: int) -> tuple[int, int]:
        """Map a span of the cleaned text to the matching span of the original."""
        if not 0 <= start < end <= len(self.text):
            raise ValueError(f"bad span {start}:{end} for length {len(self.text)}")
        return self.starts[start], self.ends[end - 1]


def clean(original: str) -> Cleaned:
    out: list[str] = []
    starts: list[int] = []
    ends: list[int] = []
    i = 0
    n = len(original)
    pending: int | None = None  # start of a dropped backslash before "&"
    while i < n:
        ch = original[i]
        if ch == "\\" and i + 1 < n and original[i + 1] in _ESCAPABLE:
            if original[i + 1] == "&":
                pending = i  # drop the backslash, let the entity logic see the "&"
                i += 1
                continue
            out.append(original[i + 1])
            starts.append(i)
            ends.append(i + 2)
            i += 2
            continue
        if ch == "&":
            m = _ENTITY.match(original, i)
            if m is not None and _is_entity(m.group(1)):
                decoded = html.unescape(f"&{m.group(1)};")
                for c in decoded:
                    out.append(c)
                    starts.append(i if pending is None else pending)
                    ends.append(m.end())
                pending = None
                i = m.end()
                continue
        out.append(ch)
        starts.append(i if pending is None else pending)
        ends.append(i + 1)
        pending = None
        i += 1
    return Cleaned("".join(out), tuple(starts), tuple(ends))


def _is_entity(name: str) -> bool:
    if name.startswith("#"):
        return True
    return f"{name};" in html.entities.html5


def clean_text(original: str) -> str:
    return clean(original).text
