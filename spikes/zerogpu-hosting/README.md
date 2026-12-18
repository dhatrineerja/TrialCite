---
title: TrialCite Hosting Test
emoji: 🔬
colorFrom: blue
colorTo: gray
sdk: gradio
sdk_version: 6.0.1
python_version: "3.12"
app_file: app.py
pinned: false
short_description: Can a free ZeroGPU Space host the TrialCite API?
---

# TrialCite hosting test

A short-lived test, not the product. It checks whether a free ZeroGPU Gradio Space can serve the TrialCite API: custom FastAPI routes, Gradio's API, and CPU embedding and reranking.

Trial data is fetched live from **ClinicalTrials.gov** (a U.S. Government database) at startup. For this test the criteria text is truncated to 1,500 characters. **Not medical advice. Use fictional patients only.**
