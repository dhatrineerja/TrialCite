"""Split a trial's eligibility text into rules with exact character offsets.

Every rule keeps ``start`` and ``end`` offsets into the original text, and
``text == criteria[start:end]`` always holds. Later stages quote rules back to
the user, and the citation checker relies on that invariant.

Nothing here is specific to one disease (ADR-0001, design rule 2).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, replace
from typing import Literal

Section = Literal["inclusion", "exclusion", "unspecified"]

# A bullet or list marker at the start of a line, followed by whitespace:
# * - + • ▪ ○ ◦ ·, "1." "1)" "(1)", "a." "a)" "(a)", and roman numerals up to x.
_BULLET = re.compile(
    r"^(?P<indent>[ \t]*)"
    r"(?P<marker>[*\-+\u2022\u25aa\u25cb\u25e6\u00b7\uf0b7]"
    r"|\(?\d{1,3}[.)](?!\d)"
    r"|\(?(?:i{1,3}|iv|vi{0,3}|ix|x)[.)]"
    r"|\(?[a-zA-Z][.)])"
    r"[ \t]+"
)
_HEAD_KIND = re.compile(r"(?i)\b(non[- ]?inclusion|inclusion|exclusion|eligibility)\b")
_HEAD_CRITERIA = re.compile(r"(?i)\bcriteri(?:a|on)\b")
_EMPTY_RULE = re.compile(r"(?i)^(?:n/?a|none|not applicable)\.?$")
_MAX_HEADING = 120
_MAX_LABEL = 200


@dataclass(frozen=True)
class Rule:
    rule_id: str
    nct_id: str
    section: Section
    group_label: str | None
    ordinal: int
    depth: int
    parent_ordinal: int | None
    start: int
    end: int
    text: str


@dataclass
class _Open:
    section: Section
    label: str | None
    depth: int
    parent: int | None
    start: int
    end: int


def _heading_kind(head: str) -> Section | None:
    """Return the section a heading opens, or None if the line isn't a heading."""
    if len(head) > _MAX_HEADING or not _HEAD_CRITERIA.search(head):
        return None
    kinds = {m.group(1).lower().replace(" ", "-") for m in _HEAD_KIND.finditer(head)}
    if not kinds:
        return None
    has_excl = "exclusion" in kinds or any(k.startswith("non") for k in kinds)
    has_incl = "inclusion" in kinds
    if has_excl and not has_incl:
        return "exclusion"
    if has_incl and not has_excl:
        return "inclusion"
    return "unspecified"


def _split_heading(line: str) -> tuple[Section, str, int | None] | None:
    """Recognise a heading line. Returns (section, label, offset of text after ':')."""
    stripped = line.strip()
    head, colon, rest = stripped.partition(":")
    kind = _heading_kind(head.strip())
    if kind is None:
        return None
    if not colon or not rest.strip():
        return kind, head.strip(), None
    # "Exclusion criteria: N/A" -> heading plus a rule on the same line.
    rest_offset = line.index(":") + 1
    rest_offset += len(line[rest_offset:]) - len(line[rest_offset:].lstrip())
    return kind, head.strip(), rest_offset


def _assign_ids(rules: list[Rule]) -> list[Rule]:
    """Give each rule an ID from its trial, section and normalised text.

    Repeats of the same text in the same section get "-2", "-3" and so on.
    """
    seen: dict[str, int] = {}
    out = []
    for rule in rules:
        norm = " ".join(rule.text.lower().split())
        digest = hashlib.sha1(f"{rule.section}|{norm}".encode()).hexdigest()[:12]
        base = f"{rule.nct_id}-{digest}"
        seen[base] = seen.get(base, 0) + 1
        rule_id = base if seen[base] == 1 else f"{base}-{seen[base]}"
        out.append(replace(rule, rule_id=rule_id))
    return out


def split_criteria(nct_id: str, criteria: str) -> list[Rule]:
    """Split eligibility text into rules.

    Rules are bullet items, or paragraphs where there are no bullets. Nested
    bullets record their parent. Heading lines set the section; other short
    lines ending in ':' become the group label of the rules under them.
    Rule IDs come from the trial ID, section and normalised text, so they stay
    the same when other parts of the trial's text change.
    """
    rules: list[Rule] = []
    section: Section = "unspecified"
    label: str | None = None
    stack: list[tuple[int, int, int]] = []  # (indent, ordinal, depth)
    current: _Open | None = None
    prev_blank = True

    def flush() -> None:
        nonlocal current
        if current is None:
            return
        text = criteria[current.start : current.end]
        if text and not _EMPTY_RULE.match(text.strip()):
            ordinal = len(rules) + 1
            rules.append(
                Rule(
                    rule_id="",  # assigned at the end
                    nct_id=nct_id,
                    section=current.section,
                    group_label=current.label,
                    ordinal=ordinal,
                    depth=current.depth,
                    parent_ordinal=current.parent,
                    start=current.start,
                    end=current.end,
                    text=text,
                )
            )
            if stack and stack[-1][1] == -1:
                stack[-1] = (stack[-1][0], ordinal, stack[-1][2])
        elif stack and stack[-1][1] == -1:
            stack.pop()
        current = None

    def open_rule(indent: int, start: int, end: int) -> None:
        nonlocal current
        flush()
        while stack and stack[-1][0] >= indent:
            stack.pop()
        depth = len(stack)
        parent = stack[-1][1] if stack else None
        stack.append((indent, -1, depth))  # ordinal filled in by flush()
        current = _Open(section, label, depth, parent, start, end)

    pos = 0
    for raw in criteria.splitlines(keepends=True):
        line_start = pos
        pos += len(raw)
        line = raw.rstrip("\r\n")
        stripped = line.strip()
        if not stripped:
            prev_blank = True
            continue
        content_end = line_start + len(line.rstrip())
        if not any(ch.isalnum() for ch in stripped):
            continue  # a line of only punctuation, such as "\\-" or "---"
        bullet = _BULLET.match(line)
        if bullet is not None and _bullet_is_heading(line[bullet.end() :]):
            bullet = None  # "* Inclusion criteria:" is a heading written as a bullet

        if bullet is None:
            heading = _split_heading(line)
            if heading is not None:
                flush()
                section, label, rest = heading
                stack.clear()
                if rest is not None and line.rstrip().endswith(":"):
                    # "Inclusion criteria: patients must meet all of the below:"
                    label = line[rest:].strip().rstrip(":").strip()
                elif rest is not None:
                    open_rule(0, line_start + rest, content_end)
                prev_blank = False
                continue

        if bullet is not None:
            indent = len(bullet.group("indent").expandtabs(4))
            open_rule(indent, line_start + bullet.end(), content_end)
        elif current is not None and (line[:1] in (" ", "\t") or not prev_blank):
            current.end = content_end  # continuation of the open rule
        elif stripped.endswith(":") and len(stripped) <= _MAX_LABEL:
            flush()
            label = stripped.rstrip(":").strip()
            stack.clear()
        else:
            indent = len(line) - len(line.lstrip())
            open_rule(indent, line_start + indent, content_end)
        prev_blank = False

    flush()
    return _assign_ids(_infer_leading_inclusion(rules))


def _bullet_is_heading(text: str) -> bool:
    """True when a bullet's text is only a heading, such as "Inclusion criteria:"."""
    head, colon, rest = text.strip().partition(":")
    return bool(colon) and not rest.strip() and _heading_kind(head.strip()) is not None


def _infer_leading_inclusion(rules: list[Rule]) -> list[Rule]:
    """Rules listed before a first "Exclusion" heading are inclusion rules.

    Many trials list inclusion rules with no heading and then start an
    "Exclusion Criteria:" section. Only that exact pattern is changed; text
    with no headings at all stays "unspecified".
    """
    first = next((r for r in rules if r.section != "unspecified"), None)
    if first is None or first.section != "exclusion":
        return rules
    return [replace(r, section="inclusion") if r.ordinal < first.ordinal else r for r in rules]
