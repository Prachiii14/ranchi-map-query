# Ranchi Map Query: ask a city's map in Hindi, English or Hinglish

By [Prachi Sinha](https://www.linkedin.com/in/prachi-sinha-289abb283) · [GitHub](https://github.com/Prachiii14) · [Instagram](https://www.instagram.com/__prachisinha/)

![Heatmap of hospitals in Ranchi](docs/heatmap.png)

**Live demo:** https://ranchi-map-query.onrender.com *(free hosting: the first load can take about a minute to wake up)*

Type a question like *"Hospital ke 500 m ke andar pharmacy dikhao"* and the answer appears on a map.
An LLM writes spatial SQL, a guard validates it, a read-only database runs it, and the result is drawn on Leaflet.
No database server: the data lives in one DuckDB file (with the spatial extension), built from OpenStreetMap.

## Features
- Hindi (देवनागरी), English and Hinglish questions, plus voice input
- Colour-coded animated pins, legend, results list, heatmap view
- **Follow-up questions**: "inme se jo bank ke paas hain wo dikhao"
- **Near me**: "mere paas ka nearest hospital" using the browser location, with a radius circle
- **Auto-repair**: if the generated SQL fails, the error is sent back to the LLM for one correction
- GeoJSON and CSV download (opens directly in QGIS)
- Reproducible benchmark with execution accuracy

## How it works
```
question (+ history, location)
   -> Gemini writes DuckDB spatial SQL (schema + few-shot prompt)
   -> sqlglot guard (single SELECT, table whitelist, no table functions)
   -> read-only DuckDB, no file/network access, 5 s timeout, row cap
   -> GeoJSON -> Leaflet map
   (on error: error text -> LLM -> corrected SQL, one retry)
```
Every table stores two geometries: `geom` (lon/lat, for the map) and `geom_m` (metres, for distance logic),
so "within 500 m" is computed in real metres.

## Benchmark
71 hand-written questions in English, Hinglish and Hindi. A prediction passes when it returns the same
geometries (map queries) or the same values (counts and aggregates) as the gold SQL.

| Set | Questions | Execution accuracy |
|---|---|---|
| Basic: filter, count, proximity, negation, roads | 42 | 100% |
| Hard: multi-condition, proximity counts, superlatives, Hindi, follow-ups | 29 | 96.6% (28/29) |
| **Overall** | **71** | **98.6% (70/71)** |

```
python eval/run_eval.py --set all --compare
```
LLM answers are cached in `data/llm_cache.json`, so re-running costs no extra API calls.

**Honest notes**
- The only miss was the elliptical follow-up *"aur banks?"* after *"Kitne ATM hain?"*. The model drew a map of banks, the benchmark expected a count. The question is genuinely ambiguous. A possible fix is to let follow-ups inherit the previous answer type.
- The auto-repair step did not change the score here, because no generated query crashed. It is a safety net, not a measured gain.
- The benchmark was written by the author, so treat the numbers as a regression test, not as an independent evaluation.

## Safety
1. sqlglot guard: one SELECT only, table whitelist, no `read_csv`-style table functions
2. Database file opened read-only
3. External file and network access disabled inside SQL
4. 5 second timeout and a row limit
5. Location is validated as numbers before it reaches the prompt
6. Rate limit per visitor and a daily cap on the public demo

## Run it locally (Windows PowerShell, from the project root)
```powershell
pip install -r requirements.txt
copy .env.example .env          # then put your GEMINI_API_KEY in .env
python scripts/load_osm.py      # one-time: downloads Ranchi OpenStreetMap data (needs internet)
cd backend
uvicorn main:app --reload
# open http://localhost:8000
```

## Deploy (Render, free plan)
Create a Python web service from this repo. Build command: `pip install -r requirements-deploy.txt`.
Start command: `cd backend && uvicorn main:app --host 0.0.0.0 --port $PORT`.
Set the environment variables `GEMINI_API_KEY`, `GEMINI_MODEL` and `PYTHON_VERSION`.
The 32 MB database file is part of the repo. A `render.yaml` blueprint is included as well.

## Project layout
```
backend/   main.py (API, rate limit) · pipeline.py (LLM, retry, cache) · sql_guard.py · db.py · schema_prompt.py
frontend/  index.html (Leaflet map UI)
scripts/   load_osm.py (OpenStreetMap -> DuckDB)
eval/      questions.jsonl · questions_hard.jsonl · run_eval.py
```

## Built by
**Prachi Sinha**, Software Engineer (Python, Django, GIS and geospatial), Ranchi, Jharkhand.

- LinkedIn: https://www.linkedin.com/in/prachi-sinha-289abb283
- GitHub: https://github.com/Prachiii14
- Instagram: https://www.instagram.com/__prachisinha/

Feedback and opportunities are welcome.

Data © OpenStreetMap contributors.