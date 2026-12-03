"""api/agent_actions.py: real EC2 actions behind the dashboard.
Add to api/main.py:   from api.agent_actions import router;  app.include_router(router)
Safe by default: nothing changes in AWS unless you start the server with APPLY_ACTIONS=1."""
import json, os
from datetime import datetime, timezone
import boto3
from fastapi import APIRouter, HTTPException

from agent.collector import DATA_DIR

router = APIRouter()
APPLY = os.getenv("APPLY_ACTIONS", "0") == "1"
_ec2 = None
def ec2_client():
    global _ec2
    if _ec2 is None:
        _ec2 = boto3.client("ec2", region_name=os.getenv("AWS_REGION"))
    return _ec2
SMALLER = {"m5.large": "t3.large", "t3.large": "t3.medium", "t3.medium": "t3.small", "t3.small": "t3.micro", "t3.micro": "t3.nano"}
LOG = DATA_DIR / "agent_log.jsonl"

def _find(name):
    res = ec2_client().describe_instances(Filters=[{"Name": "tag:Name", "Values": [name]},
        {"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}])
    found = [i for r in res["Reservations"] for i in r["Instances"]]
    if not found:
        raise HTTPException(404, f"No live instance named {name}")
    return found[0]

def _log(**kw):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a") as f:
        f.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(), **kw}) + "\n")

@router.post("/api/instances/{name}/{action}")
def act(name: str, action: str):
    ec2 = ec2_client()
    if action not in {"stop", "start", "rightsize", "schedule", "decommission"}:
        raise HTTPException(400, "Unknown action")
    inst = _find(name); iid = inst["InstanceId"]
    tags = {t["Key"]: t["Value"] for t in inst.get("Tags", [])}
    if tags.get("Protected", "").lower() == "true" and action in {"decommission", "stop"}:
        raise HTTPException(403, "Instance is tagged Protected=true")
    msg = ""
    if action == "rightsize":
        new = SMALLER.get(inst["InstanceType"])
        if not new: raise HTTPException(400, f"{inst['InstanceType']} is already the smallest size I know")
        msg = f"{inst['InstanceType']} to {new}."
    if APPLY:
        if action == "stop": ec2.stop_instances(InstanceIds=[iid])
        elif action == "start": ec2.start_instances(InstanceIds=[iid])
        elif action == "schedule":
            ec2.create_tags(Resources=[iid], Tags=[{"Key": "Schedule", "Value": "office-hours"}])
            msg = "Tagged Schedule=office-hours (your scheduler Lambda or EventBridge rule does the stopping)."
        elif action == "decommission": ec2.terminate_instances(InstanceIds=[iid])
        elif action == "rightsize":
            was = inst["State"]["Name"] == "running"
            ec2.stop_instances(InstanceIds=[iid]); ec2.get_waiter("instance_stopped").wait(InstanceIds=[iid])
            ec2.modify_instance_attribute(InstanceId=iid, InstanceType={"Value": new})
            if was: ec2.start_instances(InstanceIds=[iid])
    _log(instance=name, id=iid, action=action, applied=APPLY, note=msg)
    return {"ok": True, "dry_run": not APPLY, "message": msg}
