"""Execution-accuracy benchmark.
  python eval/run_eval.py --compare          # baseline (0 retries) vs auto-retry, prints README table
  python eval/run_eval.py --retries 1        # single run
  python eval/run_eval.py --limit 10         # quick smoke test on the first 10 questions
Passes if the prediction returns the same geometries (map queries) or same values (count/aggregate)
as the gold SQL. API errors (rate limit etc.) are NOT counted as wrong answers.
LLM answers are cached in data/llm_cache.json, so re-running costs no extra API calls."""
import argparse, collections, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from pipeline import run_with_retry, PipelineError
from db import run_query

QFILE = os.path.join(os.path.dirname(__file__), "questions.jsonl")

def rnd(o):
    if isinstance(o, float): return round(o, 5)
    if isinstance(o, list): return [rnd(x) for x in o]
    return o

def geo_key(gj):
    return {json.dumps({"t": f["geometry"]["type"], "c": rnd(f["geometry"]["coordinates"])}) for f in gj["features"]}

def val(v):
    return str(round(float(v), 1)) if isinstance(v, (int, float)) else str(v)

def row_key(rows):
    return sorted(tuple(sorted(val(v) for v in r.values())) for r in rows)

def same(pred, gold):
    if gold["geojson"]["features"]:
        return geo_key(pred["geojson"]) == geo_key(gold["geojson"])
    return row_key(pred["rows"]) == row_key(gold["rows"])

def evaluate(items, golds, retries, sleep):
    out, api_fail_streak = [], 0
    for it, gold in zip(items, golds):
        rec = {"q": it["q"], "lang": it["lang"], "type": it["type"], "pass": False, "api_error": False, "attempts": 0, "sql": "", "error": ""}
        try:
            res = run_with_retry(it["q"], retries=retries)
            rec.update(sql=res["sql"], attempts=res["attempts"], **{"pass": same(res, gold)})
            api_fail_streak = 0
        except PipelineError as e:
            rec.update(sql=e.sql, error=e.message[:150], attempts=e.attempts)
            if e.status in (429, 502):
                rec["api_error"] = True
                api_fail_streak += 1
            else:
                api_fail_streak = 0
        out.append(rec)
        tag = "API-ERR" if rec["api_error"] else ("PASS" if rec["pass"] else "FAIL")
        print(tag, f"(try {rec['attempts']}) |", it["q"], ("| " + rec["error"]) if rec["error"] else "")
        if api_fail_streak >= 3:
            print("\nStopping: 3 API errors in a row (quota or key problem). Fix that and run again; cached answers are kept.")
            break
        time.sleep(sleep)
    return out

def summarize(out, label):
    valid = [r for r in out if not r["api_error"]]
    n, ok = len(valid), sum(r["pass"] for r in valid)
    if not n:
        print(f"\n=== {label}: no valid results (all API errors) ==="); return None
    print(f"\n=== {label}: {ok}/{n} = {100*ok/n:.1f}% ({len(out)-n} API errors skipped) ===")
    for key in ("lang", "type"):
        g = collections.defaultdict(lambda: [0, 0])
        for r in valid: g[r[key]][0] += r["pass"]; g[r[key]][1] += 1
        print("  by " + key + ": " + ", ".join(f"{k} {a}/{b}" for k, (a, b) in sorted(g.items())))
    print("  fixed by retry:", sum(1 for r in valid if r["pass"] and r["attempts"] > 1))
    return 100 * ok / n

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--retries", type=int, default=1)
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--sleep", type=float, default=3.0, help="seconds between questions")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    items = [json.loads(l) for l in open(QFILE, encoding="utf-8") if l.strip()]
    if a.limit: items = items[:a.limit]
    golds = []
    for it in items:
        rows, gj = run_query(it["gold_sql"])
        golds.append({"rows": rows, "geojson": gj})
    scores = {}
    for r in ([0, 1] if a.compare else [a.retries]):
        out = evaluate(items, golds, r, a.sleep)
        scores[r] = summarize(out, f"retries={r}")
        json.dump(out, open(os.path.join(os.path.dirname(__file__), f"results_retries{r}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if a.compare and all(v is not None for v in scores.values()):
        print(f"\n| Version | Execution accuracy ({len(items)} bilingual queries) |\n|---|---|\n| Baseline (few-shot) | {scores[0]:.1f}% |\n| + auto-retry on error | {scores[1]:.1f}% |")

if __name__ == "__main__":
    main()