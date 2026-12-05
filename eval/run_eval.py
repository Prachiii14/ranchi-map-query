"""Execution-accuracy benchmark.
  python eval/run_eval.py --set hard --compare   # hard questions, baseline vs auto-retry
  python eval/run_eval.py --set basic            # the original 42 easy questions
  python eval/run_eval.py --set all --compare    # everything
  python eval/run_eval.py --limit 10             # quick smoke test
Passes if the prediction returns the same geometries (map queries) or same values (count/aggregate)
as the gold SQL. API errors (rate limit etc.) are NOT counted as wrong answers.
LLM answers are cached in data/llm_cache.json, so re-running costs no extra API calls."""
import argparse, collections, json, os, sys, time
os.environ.setdefault("MAX_ROWS", "200000")  # benchmark compares full results, not the web row cap
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from pipeline import run_with_retry, PipelineError
from db import run_query

HERE = os.path.dirname(__file__)
FILES = {"basic": "questions.jsonl", "hard": "questions_hard.jsonl"}

def load(which):
    names = list(FILES) if which == "all" else [which]
    items = []
    for n in names:
        path = os.path.join(HERE, FILES[n])
        if os.path.exists(path):
            items += [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
        else:
            print("Missing", path, "(skipped)")
    return items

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
        rec = {"q": it["q"], "lang": it["lang"], "type": it["type"], "pass": False, "api_error": False, "attempts": 0, "sql": "", "gold_sql": it["gold_sql"], "error": ""}
        try:
            res = run_with_retry(it["q"], retries=retries, history=it.get("history"))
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
    ap.add_argument("--set", default="all", choices=["basic", "hard", "all"])
    ap.add_argument("--retries", type=int, default=1)
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--sleep", type=float, default=3.0, help="seconds between questions")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    items = load(a.set)
    if a.limit: items = items[:a.limit]
    good_items, golds = [], []
    for it in items:
        try:
            rows, gj = run_query(it["gold_sql"])
        except Exception as e:
            print("BAD GOLD SQL, skipping:", it["q"], "|", str(e)[:120])
            continue
        good_items.append(it)
        golds.append({"rows": rows, "geojson": gj})
    items = good_items
    scores = {}
    for r in ([0, 1] if a.compare else [a.retries]):
        out = evaluate(items, golds, r, a.sleep)
        scores[r] = summarize(out, f"{a.set} set, retries={r}")
        json.dump(out, open(os.path.join(HERE, f"results_{a.set}_retries{r}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if a.compare and all(v is not None for v in scores.values()):
        print(f"\n| Version | Execution accuracy ({a.set} set, {len(items)} queries) |\n|---|---|\n| Baseline (few-shot) | {scores[0]:.1f}% |\n| + auto-retry on error | {scores[1]:.1f}% |")

if __name__ == "__main__":
    main()