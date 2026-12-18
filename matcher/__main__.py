"""Command-line demo: python -m matcher "58-year-old woman in Chicago ..." [--country US].

Research prototype, not medical advice. Use fictional patients only (docs/SAFETY.md).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from db.store import connect
from matcher.llm import chain_from_env, gemini_allowed
from matcher.pipeline import MatchResult, run
from retrieval.embed import FastEmbedder

DISCLAIMER = (
    "TrialCite is a research prototype, not medical advice. A possible match is not "
    "eligibility: only the trial team can decide that. Check every rule with them."
)
CACHE = Path("data/llm-cache.sqlite")
# Shown by effect on eligibility: an exclusion rule that is not met is good news.
EFFECT = {
    ("inclusion", "met"): "ok",
    ("inclusion", "not_met"): "CONFLICT",
    ("exclusion", "met"): "CONFLICT",
    ("exclusion", "not_met"): "ok",
}


def effect(section: str, verdict: str) -> str:
    if verdict == "unknown":
        return "?"
    return EFFECT.get((section, verdict), verdict.replace("_", " "))


def show(result: MatchResult, verbose: bool) -> None:
    p = result.patient
    print(f"Patient: age={p.age} sex={p.sex} condition={p.condition} stage={p.stage}")
    print(f"  treatments: {', '.join(p.prior_treatments) or '-'}; place: {p.city or '-'}")
    for d in p.dropped:
        print(f"  dropped (not in the text): {d}")
    if result.stopped:
        print("\nNeed more information before searching:")
        for q in p.questions:
            print(f"  - {q}")
        print("(or rerun with --allow-missing)")
        return
    s = result.search
    assert s is not None
    if s.place:
        print(f"  located: {s.place.city}, {s.place.region}, {s.place.country}")
    for note in s.notes:
        print(f"  note: {note}")
    print(f"\n{s.n_after_filters} recruiting trials pass the age/sex filters.\n")
    for i, r in enumerate(result.ranked, start=1):
        km = f"{r.hit.nearest_km:.0f} km" if r.hit.nearest_km is not None else "distance n/a"
        print(f"{i}. {r.hit.nct_id}  {r.title}")
        print(f"   https://clinicaltrials.gov/study/{r.hit.nct_id}  ({km})")
        if r.verdict is None:
            print(f"   not checked: {r.error}")
            continue
        v = r.verdict
        print(
            f"   {v.status.upper()}: {v.n_met} met, {v.n_not_met} not met, {v.n_unknown} unknown"
            f" ({v.n_downgraded} downgraded by the citation check) [{v.model}]"
        )
        if v.n_not_checked:
            print(f"   {v.n_not_checked} more rules were not checked (rule cap)")
        grouped = v.against_in_group
        if grouped and not verbose:
            print(
                f"   {len(grouped)} nested or cohort rules go against the patient; they may be"
                " other options (one of several). See --verbose."
            )
        hidden = {id(rv) for rv in grouped} if not verbose else set()
        shown = [
            rv
            for rv in v.rules
            if (verbose or rv.checked.verdict != "unknown") and id(rv) not in hidden
        ]
        for rv in shown:
            c = rv.checked
            met = c.verdict.replace("_", " ")
            tag = effect(rv.rule.section, c.verdict)
            if tag == "CONFLICT" and rv.in_group:
                tag = "in a group"
            print(f"   [{tag}] {rv.rule.section} rule {met}: {c.reason}")
            if c.verdict != "unknown":
                print(f'       rule: "{c.rule_quote}"  patient: "{c.patient_quote}"')
            elif c.downgraded and verbose:
                print(f"       downgraded: {c.downgraded}")
        print()
    print(DISCLAIMER)


def to_json(result: MatchResult) -> dict[str, Any]:
    return asdict(result)


def main(argv: list[str] | None = None) -> int:
    from ingest.__main__ import load_dotenv

    ap = argparse.ArgumentParser(prog="python -m matcher", description=DISCLAIMER)
    ap.add_argument("patient", help="a short description of a fictional patient")
    ap.add_argument(
        "--country",
        help="two-letter country code of the user; Gemini is only used outside EEA/CH/UK",
    )
    ap.add_argument("--area", default="breast cancer")
    ap.add_argument("--k", type=int, default=5, help="number of trials to check")
    ap.add_argument("--max-km", type=float, help="only trials with an open site this close")
    ap.add_argument("--allow-missing", action="store_true")
    ap.add_argument("--verbose", action="store_true", help="also show unknown rules")
    ap.add_argument("--json", action="store_true", help="print the full result as JSON")
    ap.add_argument("--no-cache", action="store_true")
    args = ap.parse_args(argv)

    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set (put it in .env)", file=sys.stderr)
        return 2
    llm = chain_from_env(args.country, None if args.no_cache else CACHE)
    if not llm.usable():
        print("No LLM key found: set GROQ_API_KEY (and optionally GEMINI_API_KEY)", file=sys.stderr)
        return 2
    if not gemini_allowed(args.country):
        print("(Gemini off: no --country given, or the country is in the EEA/CH/UK)")
    embedder = FastEmbedder()
    with connect(url) as conn:
        conn.autocommit = True  # read-only; no transaction held open during LLM calls
        result = run(
            conn,
            args.patient,
            llm,
            embedder,
            area=args.area,
            k=args.k,
            max_km=args.max_km,
            allow_missing=args.allow_missing,
            progress=None if args.json else (lambda m: print(f"... {m}", file=sys.stderr)),
        )
    if args.json:
        print(json.dumps({"result": to_json(result), "calls": llm.log}, default=str, indent=2))
    else:
        show(result, args.verbose)
        n = len(llm.log)
        cached = sum(1 for c in llm.log if c["cached"])
        models = sorted({c["model"] for c in llm.log})
        print(f"\nLLM calls: {n} ({cached} from cache); models: {', '.join(models)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
