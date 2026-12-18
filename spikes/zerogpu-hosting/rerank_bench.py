import json, sys, time, urllib.request, urllib.parse
from fastembed.rerank.cross_encoder import TextCrossEncoder
url = "https://clinicaltrials.gov/api/v2/studies?" + urllib.parse.urlencode({"query.cond":"breast cancer","filter.overallStatus":"RECRUITING","pageSize":"60","fields":"NCTId,BriefTitle,EligibilityModule"})
S = json.loads(urllib.request.urlopen(url, timeout=60).read().decode("utf-8"))["studies"]
docs = [s["protocolSection"]["identificationModule"]["briefTitle"] + "\n" + s["protocolSection"].get("eligibilityModule",{}).get("eligibilityCriteria","") for s in S]
q = "58-year-old woman with stage 3 breast cancer, already had chemo"
r = TextCrossEncoder("Xenova/ms-marco-MiniLM-L-6-v2"); list(r.rerank(q, docs[:2]))
for n in (10, 30, 50):
    for chars in (300, 800, 1500):
        t = time.time(); list(r.rerank(q, [d[:chars] for d in docs[:n]])); print(f"docs={n:>2} chars={chars:>4}: {round((time.time()-t)*1000)} ms")
