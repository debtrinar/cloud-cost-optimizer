"""Read and update data/proposals.json (shared by the CLI, executor and API)."""
import json
from datetime import datetime, timezone

from agent.advisor import log_event
from agent.collector import DATA_DIR

DECISIONS = {"approve": "approved", "reject": "rejected"}


def _path():
    return DATA_DIR / "proposals.json"


def load_proposals():
    path = _path()
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_proposals(proposals):
    _path().write_text(json.dumps(proposals, indent=2), encoding="utf-8")


def decide(name, decision):
    if decision not in DECISIONS:
        raise ValueError("decision must be approve or reject")
    proposals = load_proposals()
    if name not in proposals:
        raise ValueError(f"no proposal for {name}")
    if proposals[name]["status"] != "pending":
        raise ValueError(f"proposal is already {proposals[name]['status']}")
    proposals[name]["status"] = DECISIONS[decision]
    proposals[name]["decided_at"] = datetime.now(timezone.utc).isoformat()
    save_proposals(proposals)
    log_event({"type": "human_decision", "name": name, "decision": DECISIONS[decision]})
    return proposals[name]