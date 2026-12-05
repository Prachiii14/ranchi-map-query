import os, threading
import duckdb
from dotenv import load_dotenv

load_dotenv()
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_p = os.getenv("DB_PATH", "data/ranchi.duckdb")
DB_PATH = _p if os.path.isabs(_p) else os.path.join(ROOT, _p)
MAX_ROWS = int(os.getenv("MAX_ROWS", "500"))
TIMEOUT_S = 5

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


def _connect():
    con = duckdb.connect(DB_PATH, read_only=True)       # layer 1: DB opened read-only
    con.execute("LOAD spatial")
    con.execute("SET enable_external_access=false")      # layer 2: no file/network access from SQL
    return con

def run_query(sql: str):
    """Returns (rows as dicts, GeoJSON FeatureCollection)."""
    con = _connect()
    timer = threading.Timer(TIMEOUT_S, con.interrupt)    # layer 3: timeout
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
    import json
    rows, feats = [], []
    for r in raw:
        rec = dict(zip(names, r))
        g = rec.pop("__g", None)
        rec = {k: (v if isinstance(v, (int, float, str, type(None))) else str(v)) for k, v in rec.items()}
        rows.append(rec)
        if g:
            feats.append({"type": "Feature", "geometry": json.loads(g), "properties": rec})
    return rows, {"type": "FeatureCollection", "features": feats}