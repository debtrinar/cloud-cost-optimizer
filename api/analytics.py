"""api/analytics.py: read-only endpoints that feed the "AI agent analytics" charts.

Connect it in api/main.py (two lines, before the app.mount("/static", ...) line):
    from api.analytics import router as analytics_router
    app.include_router(analytics_router)
"""
import json

import pandas as pd
from fastapi import APIRouter

from agent.collector import DATA_DIR, ROOT, load_settings

router = APIRouter()

THRESHOLD_KEYS = ["idle_cpu_percent", "low_cpu_percent", "high_cpu_percent"]


@router.get("/api/agent-log")
def agent_log():
    """Compact view of data/agent_log.jsonl (no long texts, just what the charts need)."""
    path = DATA_DIR / "agent_log.jsonl"
    if not path.exists():
        return []
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        # advisor.log_event writes "time"/"type"; api/agent_actions.py writes "ts"/"instance"
        etype = e.get("type") or ("instance_action" if "instance" in e else "other")
        events.append(
            {
                "time": e.get("time") or e.get("ts"),
                "type": etype,
                "source": e.get("source", "advisor") if etype == "tool_call" else None,
                "tool": e.get("tool"),
                "name": e.get("name") or e.get("instance"),
                "action": e.get("action"),
                "decision": e.get("decision"),
                # a guardrail refusal or tool failure is logged as {"error": ...}
                "blocked": str(e.get("output", "")).startswith('{"error"'),
            }
        )
    return events


@router.get("/api/ground-truth")
def ground_truth():
    """Expected action (tests/ground_truth.csv) next to the action the rule engine chose."""
    truth_path = ROOT / "tests" / "ground_truth.csv"
    recs_path = DATA_DIR / "recommendations.csv"
    if not truth_path.exists() or not recs_path.exists():
        return []
    truth = pd.read_csv(truth_path)
    recs = pd.read_csv(recs_path)[["name", "action"]]
    merged = truth.merge(recs, left_on="instance_name", right_on="name", how="left")
    return [
        {
            "name": r["instance_name"],
            "expected": r["expected_action"],
            "actual": r["action"] if isinstance(r["action"], str) else "missing",
        }
        for _, r in merged.iterrows()
    ]


@router.get("/api/thresholds")
def thresholds():
    """Rule-engine thresholds from config/settings.yaml, drawn as lines on the CPU chart."""
    s = load_settings()
    return {k: s.get(k) for k in THRESHOLD_KEYS}
