"""Probe a running hosting-test app (local or a Space) and print pass/fail.

Usage:
  python check.py http://127.0.0.1:7860
  python check.py https://<user>-trialcite-hosting-test.hf.space
Set HF_TOKEN in the environment if the Space is private.
"""

import json
import os
import sys
import time
import urllib.request

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:7860"
TOKEN = os.environ.get("HF_TOKEN")
QUERY = "58-year-old woman with stage 3 breast cancer, already had chemo"


def call(method, path, body=None, timeout=120):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if TOKEN:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    t = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode("utf-8")
    return raw, round((time.time() - t) * 1000)


results = []


def check(name, fn):
    try:
        detail = fn()
        results.append((name, "PASS", detail))
    except Exception as e:  # noqa: BLE001 - report any failure
        results.append((name, "FAIL", f"{type(e).__name__}: {e}"))


def t_health():
    raw, ms = call("GET", "/health")
    h = json.loads(raw)
    return f"{ms} ms | {json.dumps(h)}"


def t_search():
    timings = []
    for _ in range(5):
        raw, ms = call("POST", "/search", {"query": QUERY, "k": 5})
        timings.append(ms)
    r = json.loads(raw)
    top = r["results"][0]
    return (
        f"round-trip ms {timings} | server {r['timing_ms']} | "
        f"top: {top['nct_id']} {top['title'][:60]}"
    )


def t_gradio_api():
    # Gradio's documented HTTP API: POST to get an event id, then GET the result stream.
    raw, _ = call("POST", "/gradio_api/call/search", {"data": [QUERY, 5]})
    event_id = json.loads(raw)["event_id"]
    raw, ms = call("GET", f"/gradio_api/call/search/{event_id}")
    ok = "complete" in raw and "nct_id" in raw
    if not ok:
        raise RuntimeError(raw[:300])
    return f"{ms} ms | event stream returned results"


def t_gradio_client():
    from gradio_client import Client

    c = Client(BASE, hf_token=TOKEN) if TOKEN else Client(BASE)
    t = time.time()
    r = c.predict(QUERY, 5, api_name="/search")
    return f"{round((time.time() - t) * 1000)} ms | {len(r['results'])} results"


def t_ui():
    raw, ms = call("GET", "/")
    if "gradio" not in raw.lower():
        raise RuntimeError("root page is not the Gradio UI")
    return f"{ms} ms | UI served"


check("1. custom route GET /health", t_health)
check("2. custom route POST /search (x5)", t_search)
check("3. Gradio HTTP API /gradio_api/call/search", t_gradio_api)
check("4. gradio_client predict", t_gradio_client)
check("5. Gradio UI at /", t_ui)

print(f"\nTarget: {BASE}\n")
for name, status, detail in results:
    print(f"[{status}] {name}\n        {detail}\n")
print("Summary:", sum(s == "PASS" for _, s, _ in results), "/", len(results), "passed")
