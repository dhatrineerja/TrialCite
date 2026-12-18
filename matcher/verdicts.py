"""Per-rule verdicts for one trial: one LLM call, then the citation check (ADR-0005).

For every rule the model says whether the rule's condition is true of the
patient (met), false (not_met) or can't be told (unknown), quoting the rule and
the patient description. Any met/not_met whose quotes can't be found in the
rule and in the description is turned into unknown by matcher.cite.check.

Trial status, from the checked verdicts only:
- conflict: a top-level inclusion rule is not_met, or a top-level exclusion rule is met;
- possible match: otherwise. The rest is the unknowns a clinician must check.
Only top-level rules outside cohort groups can make a conflict. Nested rules and
cohort rules are often alternatives ("one of: bladder, breast, lung"; "patients
without cancer: ..."), and the text alone can't say whether all or one must hold,
so going against one of them is shown as "in a group", never as a conflict.
Unspecified rules (no inclusion/exclusion heading) are shown but don't set status.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Literal

from db.retrieval import RuleRow, TrialDetail
from ingest.clean import clean_text
from matcher.cite import CheckedVerdict, check
from matcher.llm import FallbackChain, LLMResponse, parse_json

MAX_RULES = 60
MAX_TOKENS = 6000

SYSTEM = """You check a patient against the eligibility rules of one clinical trial.
For each numbered rule, decide whether the rule's condition is true for this patient:
- "met": the patient description shows the condition is true.
- "not_met": the patient description shows the condition is false.
- "unknown": the description does not say enough. Prefer unknown over guessing.
Something the description does not mention is unknown, not absent: "no other
cancer" is unknown unless the description says so.
Judge the rule's own condition, whatever its section: an exclusion rule that is
"met" means the patient is excluded.
For met or not_met you must copy two quotes word for word:
- rule_quote: the words of that rule that you judged;
- patient_quote: the words of the patient description that show it.
Indented rules belong to the rule above them: they may be options (one of several)
or parts of it. Judge each line on its own; a bracketed label names its group.
Never quote anything that is not in the text. Reply with JSON only:
{"verdicts": [{"n": 1, "verdict": "met|not_met|unknown", "rule_quote": "...",
"patient_quote": "...", "reason": "one short sentence"}]}
Give exactly one entry for every rule number."""

USER = """Patient description:
<<<
{patient}
>>>

Trial: {title}

Rules:
{rules}"""

Status = Literal["possible match", "conflict"]


@dataclass(frozen=True)
class RuleVerdict:
    rule: RuleRow
    checked: CheckedVerdict
    in_group: bool = False  # nested, or in a cohort: may be one option of several


@dataclass(frozen=True)
class TrialVerdict:
    nct_id: str
    status: Status
    rules: tuple[RuleVerdict, ...]
    n_met: int
    n_not_met: int
    n_unknown: int
    n_downgraded: int
    n_not_checked: int
    model: str | None
    error: str | None = None

    @property
    def conflicts(self) -> list[RuleVerdict]:
        return [rv for rv in self.rules if _is_conflict(rv)]

    @property
    def against_in_group(self) -> list[RuleVerdict]:
        """Nested or cohort rules that go against the patient (maybe just other options)."""
        return [rv for rv in self.rules if _against(rv) and rv.in_group]


_PREFIX = re.compile(r"^([^:\n]{8,120}):\s+\S")


def grouped_ordinals(rules: tuple[RuleRow, ...]) -> set[int]:
    """Rules that are nested, under a cohort label, or start with an inline cohort label.

    Inline cohorts look like "Participants with a cancer diagnosis: Age 40-75" on
    every line. A prefix counts as a cohort when it starts 2+ rules and there are
    2+ such prefixes in the section.
    """
    out = {r.ordinal for r in rules if r.depth > 0 or _useful_label(r)}
    by_prefix: dict[tuple[str, str], list[int]] = {}
    for r in rules:
        m = _PREFIX.match(clean_text(r.text))
        if r.depth == 0 and m:
            key = (r.section, " ".join(m.group(1).lower().split()))
            by_prefix.setdefault(key, []).append(r.ordinal)
    shared = {k: v for k, v in by_prefix.items() if len(v) >= 2}
    for section in {k[0] for k in shared}:
        groups = [v for k, v in shared.items() if k[0] == section]
        if len(groups) >= 2:
            out.update(o for g in groups for o in g)
    return out


def _against(rv: RuleVerdict) -> bool:
    v = rv.checked.verdict
    return (rv.rule.section == "inclusion" and v == "not_met") or (
        rv.rule.section == "exclusion" and v == "met"
    )


def _is_conflict(rv: RuleVerdict) -> bool:
    return _against(rv) and not rv.in_group


def rule_lines(rules: tuple[RuleRow, ...]) -> str:
    lines = []
    for n, r in enumerate(rules, start=1):
        label = f" [{clean_text(r.group_label or '')}]" if _useful_label(r) else ""
        text = " ".join(clean_text(r.text).split())
        lines.append(f"{'   ' * r.depth}{n}. ({r.section}{label}) {text}")
    return "\n".join(lines)


def _useful_label(r: RuleRow) -> bool:
    """A group label adds context unless it only repeats the section heading."""
    if not r.group_label:
        return False
    words = set(clean_text(r.group_label).lower().replace(":", " ").split())
    return not words <= {r.section, "criteria", "criterion", "key", "main", "general"}


def build_prompt(patient_text: str, trial: TrialDetail) -> tuple[str, str, tuple[RuleRow, ...]]:
    rules = trial.rules[:MAX_RULES]
    user = USER.format(
        patient=patient_text.strip(), title=clean_text(trial.title), rules=rule_lines(rules)
    )
    return SYSTEM, user, rules


def _claims(data: Any) -> dict[int, dict[str, Any]]:
    items = data.get("verdicts") if isinstance(data, dict) else data
    out: dict[int, dict[str, Any]] = {}
    if not isinstance(items, list):
        return out
    for item in items:
        if not isinstance(item, dict):
            continue
        raw = item.get("n")
        try:
            n = int(raw) if isinstance(raw, int | str) else -1
        except ValueError:
            continue
        out.setdefault(n, item)
    return out


def _s(v: Any) -> str | None:
    return v.strip() or None if isinstance(v, str) else None


def judge(patient_text: str, trial: TrialDetail, resp_text: str, model: str | None) -> TrialVerdict:
    """Turn an LLM answer into checked verdicts (pure; no LLM call here)."""
    rules = trial.rules[:MAX_RULES]
    try:
        claims = _claims(parse_json(resp_text))
        error = None
    except (json.JSONDecodeError, ValueError):
        claims, error = {}, "answer was not valid JSON"
    checked: list[RuleVerdict] = []
    grouped = grouped_ordinals(trial.rules)
    for n, rule in enumerate(rules, start=1):
        c = claims.get(n, {})
        cv = check(
            claimed=str(c.get("verdict", "unknown")).strip().lower(),
            rule_quote=_s(c.get("rule_quote")),
            patient_quote=_s(c.get("patient_quote")),
            reason=_s(c.get("reason")) or ("no answer for this rule" if not c else ""),
            criteria_text=trial.criteria_text,
            rule_start=rule.start,
            rule_end=rule.end,
            patient_text=patient_text,
        )
        checked.append(RuleVerdict(rule, cv, rule.ordinal in grouped))
    verdicts = [rv.checked.verdict for rv in checked]
    status: Status = "conflict" if any(_is_conflict(rv) for rv in checked) else "possible match"
    return TrialVerdict(
        nct_id=trial.nct_id,
        status=status,
        rules=tuple(checked),
        n_met=verdicts.count("met"),
        n_not_met=verdicts.count("not_met"),
        n_unknown=verdicts.count("unknown"),
        n_downgraded=sum(1 for rv in checked if rv.checked.downgraded),
        n_not_checked=max(0, len(trial.rules) - MAX_RULES),
        model=model,
        error=error,
    )


def match_trial(patient_text: str, trial: TrialDetail, llm: FallbackChain) -> TrialVerdict:
    system, user, _ = build_prompt(patient_text, trial)
    resp: LLMResponse = llm.complete(system, user, max_tokens=MAX_TOKENS)
    return judge(patient_text, trial, resp.text, f"{resp.provider}/{resp.model}")
