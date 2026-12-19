"""Independent AI labellers for the own-set trial grades (GUIDE.md Section 6).

    python -m eval.labels.ai_check run --labeller <name> [--pairs blind|all]
    python -m eval.labels.ai_check score

Labellers: gemma-4-31b (Google), gpt-oss-120b (OpenAI), qwen3.8-27b (Alibaba).
`run` asks one model, from a different family than the main labeller, to grade
case-trial pairs by the guide's Section 3 rules, given the case text and the trial's
stored title, conditions, limits and full eligibility text. It never sees anyone
else's labels. One model per labeller, no fallback, and a cache file per model (the
cache is keyed by prompt, so a shared one could hand back another model's answer).
`--pairs blind` is the 70-pair blind sheet; `all` is the whole pool. Resumable.

`score` reports Cohen's kappa between every pair of labellers (Claude, each model,
and the owner's blind sheet if filled in), on the pairs both labelled, and writes the
disagreements to eval/labels/own_v1/ai_disagreements.jsonl for review. Agreement
between models measures consistency, not correctness: models can share blind spots.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from collections import Counter
from datetime import date
from itertools import combinations
from pathlib import Path
from typing import Any

DIR = Path("eval/labels/own_v1")
GUIDE = Path("eval/labels/GUIDE.md")
OUT = DIR / "ai_trials.jsonl"
BLIND = DIR / "blind_sheet.csv"
DISAGREE = DIR / "ai_disagreements.jsonl"
SCORES = Path("eval/results/own_v1-label-agreement.json")
LABELLERS = {  # name: (provider, model, answer allowance in tokens)
    # Gemma can spend a small allowance thinking and answer empty; Groq's free tier
    # counts the allowance against its per-minute token cap, so keep it small there.
    "gemma-4-31b": ("gemini", "gemma-4-31b-it", 4096),
    "gpt-oss-120b": ("groq", "openai/gpt-oss-120b", 1024),
    "qwen3.8-27b": ("groq", "qwen/qwen3.8-27b", 1024),
}
WAITS = 15
WAIT_S = 65
MAX_DAILY_WAIT_S = 12 * 3600  # total waiting for daily limits and busy models
BUSY_WAIT_S = 300
REVIEWED = "after reviewing the AI label check"  # note on corrected labels

OUTPUT = """
Answer with JSON only: {"grade": 2 or 1 or 0, "deciding_rule": "<the trial rule that
decided a grade 1 or 0, quoted exactly, or empty for grade 2>", "reason": "<one
sentence>"}."""


def system_prompt() -> str:
    """The guide's Section 3 (grades and rules for deciding), verbatim, plus the format."""
    text = GUIDE.read_text(encoding="utf-8")
    start, end = text.index("## 3. Trial labels"), text.index("## 4. Rule labels")
    return (
        "You label clinical trials for a fictional patient, for an evaluation set. "
        "Follow these labelling rules exactly.\n\n" + text[start:end].strip() + "\n" + OUTPUT
    )


def user_prompt(case_text: str, t: Any) -> str:
    ages = f"{t.min_age_years or 'none'} to {t.max_age_years or 'none'} years"
    return (
        f"PATIENT (fictional):\n{case_text}\n\n"
        f"TRIAL {t.nct_id}: {t.title}\n"
        f"Conditions: {', '.join(t.conditions) or 'not given'}\n"
        f"Phases: {', '.join(t.phases) or 'not given'}\n"
        f"Age limits: {ages}; sex: {t.sex or 'all'}; status: recruiting\n\n"
        f"ELIGIBILITY TEXT:\n{t.criteria_text}"
    )


def blind_pairs() -> list[tuple[str, str]]:
    with BLIND.open(encoding="utf-8-sig") as f:
        return [(r["case"], r["trial"]) for r in csv.DictReader(f)]


def pool_pairs() -> list[tuple[str, str]]:
    rows = (json.loads(x) for x in (DIR / "pool.jsonl").read_text(encoding="utf-8").splitlines())
    return sorted({(r["case"], r["nct_id"]) for r in rows})


def kappa(a: list[int], b: list[int]) -> float:
    """Cohen's kappa for two raters over the same items."""
    n = len(a)
    if n == 0:
        return float("nan")
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def _grade(text: str) -> dict[str, Any] | None:
    from matcher.llm import parse_json

    try:
        ans = parse_json(text)
        if int(ans["grade"]) in (0, 1, 2):
            return {**ans, "grade": int(ans["grade"])}
    except Exception:
        pass
    return None


def daily_wait(message: str) -> float | None:
    """Seconds a daily-limit error asks us to wait ("try again in 7m12.5s"), if stated.

    Groq's daily token limit is a rolling window, so tokens come back bit by bit
    and the error says when enough will be free for this request.
    """
    if "per day" not in message and "TPD" not in message:
        return None
    m = re.search(r"try again in (?:(\d+)h)?(?:(\d+)m)?([\d.]+)s", message)
    if not m:
        return None
    h, mins, s = (float(x) if x else 0.0 for x in m.groups())
    return h * 3600 + mins * 60 + s


def ask(
    provider: Any, cache: Any, system: str, user: str, max_tokens: int = 1024
) -> tuple[dict[str, Any], Any] | None:
    """One model's grade for one pair, from the cache or the model.

    Busy or rate-limited models are retried after a wait; a daily limit that says
    when to retry, or a busy model (HTTP 503), is waited out (up to MAX_DAILY_WAIT_S
    in all). An empty or
    unreadable answer (a model can spend its whole allowance thinking) is retried
    too, and only a readable one is cached. Gives up with grade None after 3
    unreadable answers; returns None, after printing why, when it can't get one.
    """
    from matcher.llm import LLMError

    key = cache.key(system, user)
    hit = cache.get(key)
    if hit is not None and (ans := _grade(hit.text)) is not None:
        return ans, hit
    unreadable, tries, waited = 0, 0, 0.0
    last = ""
    while tries <= WAITS:
        try:
            resp = provider.complete(system, user, max_tokens)
        except (LLMError, OSError) as e:  # OSError: dropped connections, timeouts
            last = str(e) or type(e).__name__
            wait = daily_wait(last)
            if wait is None and ("HTTP 503" in last or "high demand" in last):
                wait = BUSY_WAIT_S  # the model is overloaded: wait it out, don't give up
            if wait is not None and waited + wait <= MAX_DAILY_WAIT_S:
                print(f"  limit or busy model: waiting {wait / 60:.1f} min", flush=True)
                time.sleep(wait + 5)
                waited += wait
                continue
            if "per day" in last or "TPD" in last:
                break
            tries += 1
            time.sleep(WAIT_S)
            continue
        if (ans := _grade(resp.text)) is not None:
            cache.put(key, resp)
            return ans, resp
        unreadable += 1
        if unreadable == 3:
            return {"grade": None, "reason": f"unreadable answer: {resp.text[:200]!r}"}, resp
    print(f"  giving up: {last[:300]}", flush=True)
    return None


def run(labeller: str, pairs_name: str) -> int:
    from db import retrieval as dbr
    from db.store import connect
    from eval.runners.own import load_cases
    from ingest.__main__ import load_dotenv
    from matcher.llm import Cache, GeminiProvider, GroqProvider, Provider

    load_dotenv()
    kind, model, max_tokens = LABELLERS[labeller]
    key = os.environ.get("GEMINI_API_KEY" if kind == "gemini" else "GROQ_API_KEY")
    url = os.environ.get("DATABASE_URL")
    if not key or not url:
        print("DATABASE_URL and the model's API key must be set", file=sys.stderr)
        return 2
    provider: Provider = (
        GeminiProvider(model, key) if kind == "gemini" else GroqProvider(model, key)
    )
    cache = Cache(Path(f"data/llm-cache-label-{labeller}.sqlite"))
    done = {
        (r["case"], r["nct_id"])
        for r in load_ai()
        if r["labeller"] == labeller and r["grade"] is not None
    }
    pairs = blind_pairs() if pairs_name == "blind" else pool_pairs()
    todo = [p for p in pairs if p not in done]
    print(f"{labeller}: {len(todo)} pairs to label ({len(done)} done)", flush=True)
    cases = {c["id"]: c["text"] for c in load_cases()}
    system = system_prompt()
    with connect(url) as conn, OUT.open("a", encoding="utf-8") as out:
        conn.autocommit = True
        ids = sorted({n for _, n in todo})
        details, hashes = dbr.trial_details(conn, ids), dbr.content_hashes(conn, ids)
        for case, nct in todo:
            user = user_prompt(cases[case], details[nct])
            got = ask(provider, cache, system, user, max_tokens)
            if got is None:
                print(f"{case} {nct}: no answer; stopping, re-run later.")
                return 1
            ans, resp = got
            grade = ans.get("grade")
            row = {
                "case": case,
                "nct_id": nct,
                "grade": grade,
                "deciding_rule": ans.get("deciding_rule") or "",
                "reason": ans.get("reason") or "",
                "labeller": labeller,
                "model": f"{resp.provider}/{resp.model}",
                "content_hash": hashes[nct],
                "date": date.today().isoformat(),
            }
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(f"{case} {nct}: {grade}", flush=True)
    return 0


def load_ai() -> list[dict[str, Any]]:
    if not OUT.exists():
        return []
    return [json.loads(x) for x in OUT.read_text(encoding="utf-8").splitlines()]


def score() -> int:
    from eval.runners.score import load_labels

    after = {(c, n): lab.grade for c, d in load_labels().items() for n, lab in d.items()}
    before: dict[tuple[str, str], int] = {}
    for line in (DIR / "trials.jsonl").read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        if REVIEWED not in (d.get("note") or ""):
            before[(d["case"], d["nct_id"])] = int(d["grade"])
    # agreement is reported on the labels as they were before anyone saw the AI grades
    raters: dict[str, dict[tuple[str, str], int]] = {"claude-opus-5.5": before}
    for r in load_ai():
        if r["grade"] is not None:
            raters.setdefault(r["labeller"], {})[(r["case"], r["nct_id"])] = r["grade"]
    with BLIND.open(encoding="utf-8-sig") as f:
        owner = {
            (r["case"], r["trial"]): int(r["grade (2/1/0)"])
            for r in csv.DictReader(f)
            if r["grade (2/1/0)"].strip() in ("0", "1", "2")
        }
    if owner:
        raters["owner"] = owner
    blind = set(blind_pairs())
    result: dict[str, Any] = {"raters": {k: len(v) for k, v in raters.items()}, "pairs": {}}
    for x, y in combinations(raters, 2):
        for scope in ("blind 70", "all shared"):
            common = sorted(set(raters[x]) & set(raters[y]))
            if scope == "blind 70":
                common = [p for p in common if p in blind]
            if not common or (scope == "all shared" and set(common) <= blind):
                continue
            a = [raters[x][p] for p in common]
            b = [raters[y][p] for p in common]
            ea, eb = [int(i == 2) for i in a], [int(j == 2) for j in b]
            result["pairs"][f"{x} vs {y} ({scope})"] = {
                "n": len(common),
                "agreement": round(sum(i == j for i, j in zip(a, b, strict=True)) / len(a), 4),
                "kappa": round(kappa(a, b), 4),
                # eligible (2) vs not: the line P@10 and recall use
                "eligible_agreement": round(
                    sum(i == j for i, j in zip(ea, eb, strict=True)) / len(a), 4
                ),
                "eligible_kappa": round(kappa(ea, eb), 4),
                "confusion (row x, col y)": {
                    f"{i}->{j}": n for (i, j), n in sorted(Counter(zip(a, b, strict=True)).items())
                },
            }
    ai = [k for k in raters if k not in ("claude-opus-5.5", "owner")]
    rows = []
    for p in sorted(set(raters["claude-opus-5.5"]) & set().union(*(raters[k] for k in ai))):
        votes = {k: raters[k][p] for k in raters if p in raters[k]}
        if len(set(votes.values())) > 1:
            rows.append({"case": p[0], "nct_id": p[1], **votes})
    changed = sorted(p for p in after if after[p] != before.get(p))
    result["changed_after_review"] = [
        {"case": c, "nct_id": n, "before": before.get((c, n)), "after": after[(c, n)]}
        for c, n in changed
    ]
    DISAGREE.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    result["disagreements"] = len(rows)
    SCORES.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval.labels.ai_check")
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--labeller", choices=sorted(LABELLERS), required=True)
    r.add_argument("--pairs", choices=["blind", "all"], default="blind")
    sub.add_parser("score")
    args = ap.parse_args(argv)
    return run(args.labeller, args.pairs) if args.command == "run" else score()


if __name__ == "__main__":
    raise SystemExit(main())
