"""REST API and dashboard server.

Run:  python -m uvicorn api.main:app --port 8000
Open: http://127.0.0.1:8000
"""
import json

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from agent.collector import DATA_DIR, ROOT
from agent.proposals import decide, load_proposals

app = FastAPI(title="Cloud Cost Optimizer")


def _csv(name):
    path = DATA_DIR / name
    if not path.exists():
        return []
    try:
        df = pd.read_csv(path).fillna("")
    except pd.errors.EmptyDataError:
        return []
    return json.loads(df.round(3).to_json(orient="records"))


@app.get("/api/recommendations")
def recommendations():
    return _csv("recommendations.csv")


@app.get("/api/savings")
def savings():
    return _csv("savings.csv")


@app.get("/api/costs")
def costs():
    return _csv("costs.csv")


@app.get("/api/metrics")
def metrics():
    return _csv("metrics.csv")


@app.get("/api/proposals")
def proposals():
    return load_proposals()


@app.post("/api/proposals/{name}/{decision}")
def decide_proposal(name: str, decision: str):
    try:
        return decide(name, decision)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/")
def index():
    return FileResponse(ROOT / "dashboard" / "index.html")