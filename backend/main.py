import os, time
from collections import defaultdict, deque
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from typing import Optional
from pydantic import BaseModel, Field

from pipeline import run_with_retry, PipelineError
from db import available_cities

RETRIES = int(os.getenv("SQL_RETRIES", "1"))
RATE_PER_MIN = int(os.getenv("RATE_PER_MIN", "8"))   # questions per minute per visitor
DAILY_CAP = int(os.getenv("DAILY_CAP", "300"))       # questions per day for the whole demo (protects the API quota)
_hits = defaultdict(deque)
_day = {"d": None, "n": 0}


def _limit(request: Request):
    ip = request.headers.get("x-forwarded-for", "").split(",")[-1].strip() or (request.client.host if request.client else "?")
    now, q = time.time(), _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= RATE_PER_MIN:
        raise HTTPException(429, {"error": "Too many questions. Please wait a minute.", "sql": ""})
    today = time.strftime("%Y-%m-%d")
    if _day["d"] != today:
        _day.update(d=today, n=0)
    if _day["n"] >= DAILY_CAP:
        raise HTTPException(429, {"error": "Daily demo limit reached. Please try again tomorrow.", "sql": ""})
    q.append(now)
    _day["n"] += 1


app = FastAPI(title="NL to Spatial SQL")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class Turn(BaseModel):
    question: str
    sql: str


class Loc(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class Ask(BaseModel):
    question: str = Field(max_length=300)
    history: list[Turn] = []
    location: Optional[Loc] = None
    city: str = Field(default="ranchi", max_length=40)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/cities")
def cities():
    return available_cities()


@app.post("/ask")
def ask(body: Ask, request: Request):
    _limit(request)
    t0 = time.time()
    try:
        res = run_with_retry(body.question, retries=RETRIES,
                             history=[t.model_dump() for t in body.history],
                             location=body.location.model_dump() if body.location else None,
                             city=body.city)
    except PipelineError as e:
        print("FAILED:", e.message, "| SQL:", e.sql)
        raise HTTPException(e.status, {"error": e.message, "sql": e.sql})
    res["ms"] = int((time.time() - t0) * 1000)
    return res


app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "..", "frontend"), html=True), name="ui")
