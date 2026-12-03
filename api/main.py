"""REST API and dashboard server.

Run:  python -m uvicorn api.main:app --port 8000
Open: http://127.0.0.1:8000
Real AWS actions (stop/rightsize/decommission) only run if you start with APPLY_ACTIONS=1.
"""
import json

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent.collector import DATA_DIR, ROOT
from agent.proposals import decide, load_proposals
from api.agent_actions import router as actions_router   # NEW
from api.analytics import router as analytics_router     # NEW (agent charts)

app = FastAPI(title="Cloud Cost Optimizer")
app.include_router(actions_router)                         # NEW
app.include_router(analytics_router)                       # NEW (agent charts)

SESSIONS = {}  # session_id -> chat history (in memory, cleared on restart)


class AgentRequest(BaseModel):
    message: str
    session_id: str = "default"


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


@app.post("/api/agent")
def agent_chat(req: AgentRequest):
    """Plain `def` so FastAPI runs the slow model call in a worker thread."""
    message = req.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message is empty.")
    if len(message) > 1000:
        raise HTTPException(status_code=400, detail="Message is too long (max 1000 characters).")

    if len(SESSIONS) > 50:
        SESSIONS.pop(next(iter(SESSIONS)))
    history = SESSIONS.setdefault(req.session_id, [])
    try:
        from agent.chat import run_turn

        return run_turn(history, message)
    except ImportError:
        raise HTTPException(status_code=503, detail="The ollama package is missing. Run: pip install ollama")
    except Exception as e:
        text = str(e)
        if "connect" in text.lower() or "refused" in text.lower():
            raise HTTPException(status_code=503, detail="Ollama is not running. Start it with: ollama serve")
        raise HTTPException(status_code=500, detail=f"Agent error: {text}")


@app.post("/api/agent/reset")
def agent_reset(req: AgentRequest):
    SESSIONS.pop(req.session_id, None)
    return {"ok": True}


@app.get("/")
def index():
    return FileResponse(ROOT / "dashboard" / "index.html")


# NEW: serves penny.css and penny.js from dashboard/ at /static/...  (keep this LAST)
app.mount("/static", StaticFiles(directory=ROOT / "dashboard"), name="static")