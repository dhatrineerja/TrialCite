"""The resumable extraction loop that the Kaggle notebook runs.

The model is passed in as a function from chats to answers, so this file needs no
GPU library and the loop can be tested without one. Answers are appended to a
JSONL file after every batch: after a session timeout, run it again with the same
file and only the missing prompts are sent.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

from extract.fields import EXTRACT_VERSION, cues, messages, parse, prompt_key

Chat = list[dict[str, str]]
Generate = Callable[[Sequence[Chat]], list[str]]


def with_parents(rules: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add each nested rule's parent text, which gives it context."""
    rows = list(rules)
    text = {(r["nct_id"], r["ordinal"]): r["text"] for r in rows}
    return [{**r, "parent": text.get((r["nct_id"], r["parent_ordinal"]))} for r in rows]


def candidates(rules: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in rules if cues(r["text"])]


def load_answers(path: Path, model: str) -> dict[str, str]:
    """Earlier answers by prompt, for this model and version. A cut-off last line is skipped."""
    out: dict[str, str] = {}
    if not path.exists():
        return out
    # not splitlines(): trial text can hold other line-separator characters
    for line in path.read_text(encoding="utf-8").split("\n"):
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        if d["model"] == model and d["version"] == EXTRACT_VERSION:
            out[d["key"]] = d["answer"]
    return out


def run(
    rules: list[dict[str, Any]],
    generate: Generate,
    model: str,
    answers_path: Path,
    batch_size: int = 32,
    max_seconds: float | None = None,
    say: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Send every distinct prompt once. Stops cleanly at max_seconds."""
    done = load_answers(answers_path, model)
    todo: dict[str, Chat] = {}
    for r in candidates(rules):
        key = prompt_key(r["section"], r["text"], r["parent"])
        if key not in done:
            todo.setdefault(key, messages(r["section"], r["text"], r["parent"]))
    # similar lengths together: less padding, faster batches
    order = sorted(todo, key=len)
    say(f"{len(order)} prompts to run, {len(done)} already done")
    t0 = time.monotonic()
    n = 0
    answers_path.parent.mkdir(parents=True, exist_ok=True)
    # A session that died while writing leaves a cut-off line; start a fresh one after it.
    torn = answers_path.exists() and answers_path.read_bytes()[-1:] not in (b"", b"\n")
    with answers_path.open("a", encoding="utf-8") as f:
        if torn:
            f.write("\n")
        for i in range(0, len(order), batch_size):
            if max_seconds is not None and time.monotonic() - t0 > max_seconds:
                say("time limit reached; run again to continue")
                break
            keys = order[i : i + batch_size]
            for key, answer in zip(keys, generate([todo[k] for k in keys]), strict=True):
                row = {"key": key, "model": model, "version": EXTRACT_VERSION, "answer": answer}
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            n += len(keys)
            if (i // batch_size) % 20 == 0:
                rate = n / max(time.monotonic() - t0, 1e-9)
                left = (len(order) - n) / rate / 60
                say(f"{n}/{len(order)} prompts, {rate:.1f}/s, about {left:.0f} min left")
    return {"sent": n, "left": len(order) - n, "seconds": round(time.monotonic() - t0, 1)}


def results(
    rules: list[dict[str, Any]], answers: dict[str, str], model: str
) -> list[dict[str, Any]]:
    """One checked row per candidate rule that has an answer."""
    out = []
    for r in candidates(rules):
        answer = answers.get(prompt_key(r["section"], r["text"], r["parent"]))
        if answer is None:
            continue
        out.append(
            {
                "rule_id": r["rule_id"],
                "nct_id": r["nct_id"],
                "content_hash": r["content_hash"],
                "ordinal": r["ordinal"],
                "section": r["section"],
                "model": model,
                "version": EXTRACT_VERSION,
                **parse(r["text"], answer).as_json(),
            }
        )
    return out


def summary(rules: list[dict[str, Any]], rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_field: dict[str, int] = {}
    for row in rows:
        for name in {f["field"] for f in row["facts"]}:
            by_field[name] = by_field.get(name, 0) + 1
    return {
        "rules": len(rules),
        "candidates": len(candidates(rules)),
        "answered": len(rows),
        "with_facts": sum(bool(r["facts"]) for r in rows),
        "complete": sum(r["complete"] for r in rows),
        "errors": sum(r["error"] is not None for r in rows),
        "facts_dropped": sum(len(r["dropped"]) for r in rows),
        "rules_by_field": dict(sorted(by_field.items())),
    }
