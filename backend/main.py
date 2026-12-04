import os, time
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from typing import Optional
from pydantic import BaseModel, Field

from pipeline import run_with_retry, PipelineError

RETRIES = int(os.getenv("SQL_RETRIES", "1"))

app = FastAPI(title="NL to Spatial SQL")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class Turn(BaseModel):
    question: str
    sql: str


class Loc(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class Ask(BaseModel):
    question: str
    history: list[Turn] = []
    location: Optional[Loc] = None


@app.post("/ask")
def ask(body: Ask):
    t0 = time.time()
    try:
        res = run_with_retry(body.question, retries=RETRIES,
                             history=[t.model_dump() for t in body.history],
                             location=body.location.model_dump() if body.location else None)
    except PipelineError as e:
        print("FAILED:", e.message, "| SQL:", e.sql)
        raise HTTPException(e.status, {"error": e.message, "sql": e.sql})
    res["ms"] = int((time.time() - t0) * 1000)
    return res


app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "..", "frontend"), html=True), name="ui")