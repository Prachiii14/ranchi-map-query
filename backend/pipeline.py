"""question -> SQL -> validate -> run, with automatic retry on failure."""
import hashlib, json, os, re, threading, time
from dotenv import load_dotenv
from google import genai
from pyproj import Transformer
from db import run_query, CITIES

from schema_prompt import build_prompt, build_fix_prompt, build_context
from sql_guard import clean, validate, UnsafeSQL
from db import run_query

load_dotenv(override=True)
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
print("Using model:", MODEL)
_T = Transformer.from_crs(4326, 32645, always_xy=True)  # lon/lat -> metres (matches geom_m)


class PipelineError(Exception):
    def __init__(self, message, sql="", status=422, attempts=1):
        super().__init__(message)
        self.message, self.sql, self.status, self.attempts = message, sql, status, attempts


CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "llm_cache.json")
_USE_CACHE = os.getenv("LLM_CACHE", "1") == "1"
_lock = threading.Lock()
try:
    _cache = json.load(open(CACHE_PATH, encoding="utf-8")) if _USE_CACHE else {}
except Exception:
    _cache = {}


def _save_cache():
    try:
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(_cache, f, ensure_ascii=False)
    except Exception:
        pass


def _llm(prompt: str) -> str:
    key = hashlib.sha256((MODEL + prompt).encode()).hexdigest()
    if _USE_CACHE and key in _cache:
        return _cache[key]
    for attempt in range(3):
        try:
            text = clean(client.models.generate_content(model=MODEL, contents=prompt).text)
            if _USE_CACHE:
                with _lock:
                    _cache[key] = text
                    _save_cache()
            return text
        except Exception as e:
            msg = str(e)
            if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                if "PerDay" in msg:
                    raise PipelineError("Gemini daily free quota is finished. Try again tomorrow or use another API key.", status=429)
                m = re.search(r"retry in ([\d.]+)s", msg) or re.search(r"retryDelay'?\"?: ?'?\"?(\d+)s", msg)
                wait = min(float(m.group(1)) + 1, 30) if m else 15
                if attempt < 2:
                    time.sleep(wait)
                    continue
                raise PipelineError("Gemini rate limit hit. Wait a minute and try again.", status=429)
            raise PipelineError(f"Gemini error: {msg[:300]}", status=502)


def generate_sql(question: str, context: str = "", city: str = "Ranchi") -> str:
    return _llm(build_prompt(question, context, city))


def run_with_retry(question: str, retries: int = 1, history=None, location=None, city: str = "ranchi"):
    """Returns dict(sql, rows, geojson, attempts). Raises PipelineError."""
    if city not in CITIES:
        raise PipelineError("Unknown city", status=400)
    label = CITIES[city]["label"]
    loc = None
    if location:
        x, y = _T.transform(location["lng"], location["lat"])
        loc = {**location, "x": round(x, 1), "y": round(y, 1)}
    hist = [{"question": h["question"][:300], "sql": h["sql"][:1500]} for h in (history or [])[-3:]]
    context = build_context(hist, loc)
    sql = generate_sql(question, context, label)
    for i in range(retries + 1):
        try:
            rows, geojson = run_query(validate(sql), city)
            return {"sql": sql, "rows": rows, "geojson": geojson, "attempts": i + 1}
        except PipelineError:
            raise
        except Exception as e:
            err = str(e)
            status = 400 if isinstance(e, UnsafeSQL) else 422
            if i == retries:
                raise PipelineError(err, sql=sql, status=status, attempts=i + 1)
            sql = _llm(build_fix_prompt(question, sql, err, context, label))
