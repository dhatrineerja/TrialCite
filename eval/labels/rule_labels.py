"""Rule labels for the verdict sample (eval/labels/GUIDE.md, Section 4).

Two passes, so the first label is made without seeing the pipeline's verdict:

    python -m eval.labels.rule_labels sheet  [--trials N]   # rules, no verdicts
    python -m eval.labels.rule_labels add    --labeller L   # stdin: CASE NCT: 1m 2n 3u ...
    python -m eval.labels.rule_labels quotes                # met/not_met verdicts + quotes
    python -m eval.labels.rule_labels addq   --labeller L   # stdin: CASE NCT: 3y 7n

m = met, n = not_met, u = unknown; y/n = the quotes do / don't support the verdict.
A note can follow a code after a colon, with underscores for spaces: 4n:age_limit.
Labels go to eval/labels/own_v1/rules.jsonl (append-only; the last label wins).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

VERDICTS = Path("eval/results/own_v1-verdicts.jsonl")
OUT = Path("eval/labels/own_v1/rules.jsonl")
SAMPLE = Path("eval/labels/own_v1/rule_sample.txt")  # the half that gets rule labels
CODES = {"m": "met", "n": "not_met", "u": "unknown"}
_ITEM = re.compile(r"^(\d+)([mnuy])(?::(\S+))?$")


def load_verdicts(path: Path = VERDICTS) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_labels(path: Path = OUT) -> dict[tuple[str, str, int], dict[str, Any]]:
    out: dict[tuple[str, str, int], dict[str, Any]] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            d = json.loads(line)
            key = (d["case"], d["nct_id"], d["ordinal"])
            out[key] = {**out.get(key, {}), **{k: v for k, v in d.items() if v is not None}}
    return out


def parse_line(line: str) -> tuple[str, str, list[tuple[int, str, str | None]]]:
    head, _, body = line.partition(":")
    case, nct = head.split()
    items = []
    for tok in body.split():
        m = _ITEM.match(tok)
        if not m:
            raise ValueError(f"bad item {tok!r} in {line!r}")
        note = m.group(3).replace("_", " ") if m.group(3) else None
        items.append((int(m.group(1)), m.group(2), note))
    return case, nct, items


def rule_texts(nct_ids: list[str]) -> dict[str, dict[int, Any]]:
    from db import retrieval as dbr
    from db.store import connect
    from ingest.__main__ import load_dotenv

    load_dotenv()
    with connect(os.environ["DATABASE_URL"]) as conn:
        conn.autocommit = True
        details = dbr.trial_details(conn, nct_ids)
    return {n: {r.ordinal: r for r in d.rules} for n, d in details.items()}


def main(argv: list[str] | None = None) -> int:
    from eval.runners.own import load_cases

    ap = argparse.ArgumentParser(prog="python -m eval.labels.rule_labels")
    ap.add_argument("command", choices=["sheet", "add", "quotes", "addq"])
    ap.add_argument("--labeller")
    ap.add_argument("--trials", type=int, default=None, help="only the first N verdict rows")
    args = ap.parse_args(argv)
    rows = load_verdicts()
    if SAMPLE.exists():
        keep = {
            tuple(x.split())
            for x in SAMPLE.read_text(encoding="utf-8").splitlines()
            if x.strip() and not x.startswith("#")
        }
        rows = [r for r in rows if (r["case"], r["nct_id"]) in keep]
    rows = rows[: args.trials]
    labels = load_labels()

    if args.command in ("sheet", "quotes"):
        texts = {c["id"]: c["text"] for c in load_cases()}
        rules = rule_texts(sorted({r["nct_id"] for r in rows}))
        for r in rows:
            todo = [
                v
                for v in r["rules"]
                if (args.command == "sheet" and "label" not in labels.get(_k(r, v), {}))
                or (
                    args.command == "quotes"
                    and v["verdict"] in ("met", "not_met")
                    and "quote_supports" not in labels.get(_k(r, v), {})
                )
            ]
            if not todo:
                continue
            print(f"\n### {r['case']} {r['nct_id']}\nPATIENT: {texts[r['case']]}")
            for v in todo:
                rule = rules[r["nct_id"]][v["ordinal"]]
                ind = "  " * rule.depth
                line = f"{ind}{v['ordinal']}.{rule.section[0].upper()} {rule.text[:220]}"
                if args.command == "quotes":
                    mine = labels.get(_k(r, v), {}).get("label", "?")
                    line += (
                        f"\n{ind}   -> {v['verdict']} (mine: {mine}) rule: {v['rule_quote']!r}"
                        f" | patient: {v['patient_quote']!r}"
                    )
                print(line)
        return 0

    if not args.labeller:
        print("--labeller is required", file=sys.stderr)
        return 2
    known = {(r["case"], r["nct_id"]): r for r in rows}
    today = date.today().isoformat()
    n = 0
    with OUT.open("a", encoding="utf-8") as out:
        for line in sys.stdin:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            case, nct, items = parse_line(line)
            row = known.get((case, nct))
            if row is None:
                raise ValueError(f"{case} {nct} is not in the verdict sample")
            ords = {v["ordinal"]: v for v in row["rules"]}
            for ordinal, code, note in items:
                if ordinal not in ords:
                    raise ValueError(f"{case} {nct}: rule {ordinal} was not judged")
                rec: dict[str, Any] = {"case": case, "nct_id": nct, "ordinal": ordinal}
                if args.command == "add":
                    if code not in CODES:
                        raise ValueError(f"{case} {nct} {ordinal}: use m, n or u")
                    rec["label"] = CODES[code]
                else:
                    if code not in ("y", "n"):
                        raise ValueError(f"{case} {nct} {ordinal}: use y or n")
                    if ords[ordinal]["verdict"] not in ("met", "not_met"):
                        raise ValueError(f"{case} {nct} {ordinal}: verdict was unknown")
                    rec["quote_supports"] = code == "y"
                rec |= {
                    "content_hash": row["content_hash"],
                    "labeller": args.labeller,
                    "date": today,
                    "note": note,
                }
                out.write(json.dumps(rec) + "\n")
                n += 1
    print(f"added {n} labels")
    return 0


def _k(r: dict[str, Any], v: dict[str, Any]) -> tuple[str, str, int]:
    return (r["case"], r["nct_id"], v["ordinal"])


if __name__ == "__main__":
    raise SystemExit(main())
