"""Data collection layer.

Pulls the EC2 inventory, CloudWatch utilisation metrics and Cost Explorer
billing data, and saves them as CSV files in the data/ folder.
"""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

# column name -> (CloudWatch metric name, statistic)
METRICS = {
    "cpu_percent": ("CPUUtilization", "Average"),
    "network_in_bytes": ("NetworkIn", "Sum"),
    "network_out_bytes": ("NetworkOut", "Sum"),
    "ebs_read_ops": ("EBSReadOps", "Sum"),
    "ebs_write_ops": ("EBSWriteOps", "Sum"),
}


def load_settings():
    with open(ROOT / "config" / "settings.yaml") as f:
        return yaml.safe_load(f)


def list_instances(ec2, project_tag):
    """Return a table of this project's EC2 instances with their tags."""
    paginator = ec2.get_paginator("describe_instances")
    pages = paginator.paginate(
        Filters=[
            {"Name": "tag:Project", "Values": [project_tag]},
            {
                "Name": "instance-state-name",
                "Values": ["pending", "running", "stopping", "stopped"],
            },
        ]
    )
    rows = []
    for page in pages:
        for reservation in page["Reservations"]:
            for inst in reservation["Instances"]:
                tags = {t["Key"]: t["Value"] for t in inst.get("Tags", [])}
                rows.append(
                    {
                        "instance_id": inst["InstanceId"],
                        "name": tags.get("Name", ""),
                        "instance_type": inst["InstanceType"],
                        "state": inst["State"]["Name"],
                        "launch_time": inst["LaunchTime"].isoformat(),
                        "environment": tags.get("Environment", ""),
                        "schedule": tags.get("Schedule", ""),
                        "purpose": tags.get("Purpose", ""),
                    }
                )
    return pd.DataFrame(rows)


def get_metric(cw, instance_id, metric_name, statistic, days, period):
    """Return a list of (timestamp, value) pairs for one metric of one instance."""
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    resp = cw.get_metric_statistics(
        Namespace="AWS/EC2",
        MetricName=metric_name,
        Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
        StartTime=start,
        EndTime=end,
        Period=period,
        Statistics=[statistic],
    )
    return [(p["Timestamp"], p[statistic]) for p in resp["Datapoints"]]


def collect_metrics(cw, instances, days, period):
    """Return one table with every metric for every instance, one row per time slot."""
    frames = []
    for _, inst in instances.iterrows():
        series = {}
        for column, (metric_name, statistic) in METRICS.items():
            points = get_metric(
                cw, inst["instance_id"], metric_name, statistic, days, period
            )
            if points:
                series[column] = pd.Series(dict(points))
        if not series:
            print(f"  no data yet for {inst['name']} ({inst['instance_id']})")
            continue
        df = pd.DataFrame(series).sort_index()
        df.index.name = "timestamp"
        df["instance_id"] = inst["instance_id"]
        df["name"] = inst["name"]
        frames.append(df.reset_index())
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def collect_costs(ce, days):
    """Return daily cost per AWS service from Cost Explorer."""
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=days)
    rows = []
    token = None
    while True:
        kwargs = dict(
            TimePeriod={"Start": start.isoformat(), "End": end.isoformat()},
            Granularity="DAILY",
            Metrics=["UnblendedCost"],
            GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
        )
        if token:
            kwargs["NextPageToken"] = token
        resp = ce.get_cost_and_usage(**kwargs)
        for day in resp["ResultsByTime"]:
            for group in day["Groups"]:
                rows.append(
                    {
                        "date": day["TimePeriod"]["Start"],
                        "service": group["Keys"][0],
                        "cost_usd": float(group["Metrics"]["UnblendedCost"]["Amount"]),
                    }
                )
        token = resp.get("NextPageToken")
        if not token:
            break
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description="Collect AWS usage and cost data")
    parser.add_argument(
        "--skip-costs",
        action="store_true",
        help="Skip Cost Explorer (each API call costs about $0.01)",
    )
    args = parser.parse_args()

    settings = load_settings()
    session = boto3.Session(region_name=settings["region"])
    ec2 = session.client("ec2")
    cw = session.client("cloudwatch")
    ce = session.client("ce", region_name="us-east-1")  # Cost Explorer lives in us-east-1

    DATA_DIR.mkdir(exist_ok=True)

    print("1/3 Listing instances...")
    instances = list_instances(ec2, settings["project_tag"])
    instances.to_csv(DATA_DIR / "instances.csv", index=False)
    print(f"  found {len(instances)} instance(s)")
    if instances.empty:
        print("No instances found. Is terraform apply done, and is the region right?")
        return

    print("2/3 Reading CloudWatch metrics...")
    metrics = collect_metrics(
        cw,
        instances,
        settings["lookback_days"],
        settings["metric_period_seconds"],
    )
    metrics.to_csv(DATA_DIR / "metrics.csv", index=False)
    print(f"  saved {len(metrics)} metric rows")

    if args.skip_costs:
        print("3/3 Skipping costs (--skip-costs)")
    else:
        print("3/3 Reading Cost Explorer...")
        costs = collect_costs(ce, settings["cost_lookback_days"])
        costs.to_csv(DATA_DIR / "costs.csv", index=False)
        print(f"  saved {len(costs)} cost rows")

    if not metrics.empty:
        print("\nAverage CPU per instance:")
        summary = metrics.groupby("name")["cpu_percent"].agg(["count", "mean", "max"])
        print(summary.round(2))

    print(f"\nFiles saved in {DATA_DIR}")


if __name__ == "__main__":
    main()