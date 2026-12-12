import os, threading, json
import duckdb
from dotenv import load_dotenv

load_dotenv()
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_p = os.getenv("DB_PATH", "data/ranchi.duckdb")
RANCHI_PATH = _p if os.path.isabs(_p) else os.path.join(ROOT, _p)
MAX_ROWS = int(os.getenv("MAX_ROWS", "500"))
TIMEOUT_S = 5

# key -> label and map centre. Each city has its own file: data/<key>.duckdb (Ranchi uses DB_PATH).
CITIES = {
    "ranchi": {"label": "Ranchi", "center": [23.3441, 85.3096]},
    "jamshedpur": {"label": "Jamshedpur", "center": [22.8046, 86.2029]},
    "dhanbad": {"label": "Dhanbad", "center": [23.7957, 86.4304]},
}


def city_path(key: str) -> str:
    return RANCHI_PATH if key == "ranchi" else os.path.join(ROOT, "data", f"{key}.duckdb")


def available_cities():
    """Only the cities whose database file exists on this server."""
    return [{"key": k, **v} for k, v in CITIES.items() if os.path.exists(city_path(k))]


def _ensure_spatial():
    """On a fresh server the extension is not installed yet: install it once at start-up."""
    c = duckdb.connect()
    try:
        try:
            c.execute("LOAD spatial")
        except Exception:
            c.execute("INSTALL spatial")
            c.execute("LOAD spatial")
    finally:
        c.close()

_ensure_spatial()


def _connect(city: str):
    if city not in CITIES:
        raise ValueError(f"Unknown city: {city}")
    con = duckdb.connect(city_path(city), read_only=True)   # layer 1: DB opened read-only
    con.execute("LOAD spatial")
    con.execute("SET enable_external_access=false")          # layer 2: no file/network access from SQL
    return con


def run_query(sql: str, city: str = "ranchi"):
    """Returns (rows as dicts, GeoJSON FeatureCollection)."""
    con = _connect(city)
    timer = threading.Timer(TIMEOUT_S, con.interrupt)        # layer 3: timeout
    timer.start()
    try:
        desc = con.execute(f"DESCRIBE SELECT * FROM ({sql}) q").fetchall()
        cols, geom_col = [], None
        for name, typ, *_ in desc:
            if name == "geom_m":
                continue
            if str(typ).upper().startswith("GEOMETRY"):
                if name == "geom":
                    geom_col = name
                continue
            cols.append(name)
        select = [f'"{c}"' for c in cols]
        if geom_col:
            select.append('ST_AsGeoJSON(geom) AS __g')
        cur = con.execute(f"SELECT {', '.join(select)} FROM ({sql}) q LIMIT {MAX_ROWS}")
        names = [d[0] for d in cur.description]
        raw = cur.fetchall()
    finally:
        timer.cancel()
        con.close()
    rows, feats = [], []
    for r in raw:
        rec = dict(zip(names, r))
        g = rec.pop("__g", None)
        rec = {k: (v if isinstance(v, (int, float, str, type(None))) else str(v)) for k, v in rec.items()}
        rows.append(rec)
        if g:
            feats.append({"type": "Feature", "geometry": json.loads(g), "properties": rec})
    return rows, {"type": "FeatureCollection", "features": feats}
