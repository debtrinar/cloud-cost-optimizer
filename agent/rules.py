"""Analytics and recommendation layer.

Reads data/instances.csv and data/metrics.csv, computes utilisation statistics
for every instance and classifies each one with simple, explainable rules.
Writes data/recommendations.csv.
"""
import pandas as pd

from agent.collector import DATA_DIR, load_settings


def _is_office(idx_local, oh):
    """True for each timestamp that falls inside office hours."""
    mask = (idx_local.hour >= oh["start_hour"]) & (idx_local.hour < oh["end_hour"])
    if oh.get("weekdays_only", True):
        mask = mask & (idx_local.dayofweek < 5)
    return mask


def compute_stats(df, settings):
    """Compute utilisation statistics for ONE instance.

    df holds that instance's rows from metrics.csv.
    """
    period = settings["metric_period_seconds"]
    step = pd.Timedelta(seconds=period)
    period_hours = period / 3600

    stats = {
        "hours_observed": 0.0,
        "mean_cpu": float("nan"),
        "p95_cpu": float("nan"),
        "max_cpu": float("nan"),
        "network_mb_per_hour": float("nan"),
        "offhours_running_pct": float("nan"),
    }
    if df.empty:
        return stats

    stats["hours_observed"] = len(df) * period_hours

    cpu = df["cpu_percent"].dropna()
    if len(cpu):
        stats["mean_cpu"] = cpu.mean()  # Eq. (1): U(i) = (1/T) * sum of u(i,t)
        stats["p95_cpu"] = cpu.quantile(0.95)
        stats["max_cpu"] = cpu.max()

    net = df["network_in_bytes"].fillna(0) + df["network_out_bytes"].fillna(0)
    stats["network_mb_per_hour"] = net.mean() / period_hours / 1_000_000

    # Off-hours running: of all off-hours time slots between the first and last
    # data point, what percentage have data? (No data = instance was stopped.)
    oh = settings["office_hours"]
    ts = pd.to_datetime(df["timestamp"], utc=True)
    slots = pd.DatetimeIndex(ts.dt.floor(step).unique())
    grid = pd.date_range(slots.min(), slots.max(), freq=step)
    off_mask = ~_is_office(grid.tz_convert(oh["timezone"]), oh)
    off_slots = grid[off_mask]
    if len(off_slots):
        stats["offhours_running_pct"] = 100 * off_slots.isin(slots).sum() / len(off_slots)

    return stats


def classify(stats, schedule_tag, settings):
    """Return (action, reason) for one instance. First matching rule wins."""
    hours = stats["hours_observed"]
    if hours < settings["min_data_hours"] or pd.isna(stats["mean_cpu"]):
        return (
            "insufficient_data",
            f"only {hours:.0f}h of data, need {settings['min_data_hours']}h",
        )

    mean_cpu = stats["mean_cpu"]
    net = stats["network_mb_per_hour"]

    off_pct = stats["offhours_running_pct"]
    if (
        schedule_tag == "office-hours"
        and not pd.isna(off_pct)
        and off_pct >= settings["offhours_running_percent"]
    ):
        return (
            "schedule",
            f"tagged office-hours but running {off_pct:.0f}% of off-hours",
        )

    if mean_cpu < settings["idle_cpu_percent"] and net < settings["idle_network_mb_per_hour"]:
        return (
            "decommission",
            f"idle: mean CPU {mean_cpu:.1f}% and network {net:.2f} MB/h",
        )

    if mean_cpu < settings["low_cpu_percent"]:
        if stats["p95_cpu"] > settings["high_cpu_percent"]:
            return (
                "retain",
                f"low mean CPU ({mean_cpu:.1f}%) but spiky (p95 {stats['p95_cpu']:.0f}%)",
            )
        return "downsize", f"underused: mean CPU {mean_cpu:.1f}% is below {settings['low_cpu_percent']}%"

    if mean_cpu > settings["high_cpu_percent"]:
        return "upsize", f"overloaded: mean CPU {mean_cpu:.1f}% is above {settings['high_cpu_percent']}%"

    return "retain", f"healthy: mean CPU {mean_cpu:.1f}%"


def run():
    settings = load_settings()
    instances = pd.read_csv(DATA_DIR / "instances.csv").fillna("")
    metrics = pd.read_csv(DATA_DIR / "metrics.csv")

    rows = []
    for _, inst in instances.iterrows():
        df = metrics[metrics["instance_id"] == inst["instance_id"]]
        stats = compute_stats(df, settings)
        action, reason = classify(stats, inst["schedule"], settings)
        rows.append(
            {
                "name": inst["name"],
                "instance_id": inst["instance_id"],
                "instance_type": inst["instance_type"],
                "state": inst["state"],
                "schedule_tag": inst["schedule"],
                **stats,
                "action": action,
                "reason": reason,
            }
        )

    out = pd.DataFrame(rows)
    out.to_csv(DATA_DIR / "recommendations.csv", index=False)

    cols = ["name", "hours_observed", "mean_cpu", "network_mb_per_hour",
            "offhours_running_pct", "action"]
    print(out[cols].round(2).to_string(index=False))
    print()
    for _, r in out.iterrows():
        print(f"{r['name']}: {r['action']}  ({r['reason']})")
    print(f"\nSaved {DATA_DIR / 'recommendations.csv'}")


if __name__ == "__main__":
    run()