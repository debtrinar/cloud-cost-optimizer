"""Carry out APPROVED proposals. Dry run by default; add --apply to act."""
import argparse
from datetime import datetime, timezone

import boto3
import pandas as pd

from agent.advisor import log_event
from agent.collector import DATA_DIR, load_settings
from agent.proposals import load_proposals, save_proposals


def main():
    parser = argparse.ArgumentParser(description="Execute approved proposals")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Really stop the instances (default: only print the plan)",
    )
    args = parser.parse_args()

    settings = load_settings()
    ec2 = boto3.client("ec2", region_name=settings["region"])
    proposals = load_proposals()
    recs = pd.read_csv(DATA_DIR / "recommendations.csv").fillna("").set_index("name")

    approved = {n: p for n, p in proposals.items() if p["status"] == "approved"}
    if not approved:
        print("No approved proposals. Approve one with: python -m agent.approve approve NAME")
        return

    for name, p in approved.items():
        instance_id = recs.loc[name, "instance_id"]
        if p["action"] in ("decommission", "schedule"):
            step = f"stop instance {instance_id} ({name})"
            if args.apply:
                ec2.stop_instances(InstanceIds=[instance_id])
                p["status"] = "executed"
                p["executed_at"] = datetime.now(timezone.utc).isoformat()
                log_event({"type": "executed", "name": name, "action": p["action"], "step": step})
                print("DONE:", step)
            else:
                print("PLAN:", step, "(dry run, add --apply to do it)")
        else:
            print(f"MANUAL: '{p['action']}' for {name} needs a Terraform change to instance_type")

    if args.apply:
        save_proposals(proposals)


if __name__ == "__main__":
    main()