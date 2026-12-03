"""Estimate monthly compute savings from the rule engine's recommendations."""
import pandas as pd

from agent.collector import DATA_DIR, load_settings


def office_hours_per_week(oh):
    days = 5 if oh.get("weekdays_only", True) else 7
    return (oh["end_hour"] - oh["start_hour"]) * days


def estimate(row, settings):
    """Return (baseline, saving) in USD per month for one instance."""
    prices = settings["hourly_price_usd"]
    price = prices.get(row["instance_type"])
    if price is None:
        return None, None
    hours = settings["hours_per_month"]
    baseline = price * hours
    action = row["action"]

    if action == "decommission":
        saving = baseline
    elif action == "schedule":
        run_fraction = office_hours_per_week(settings["office_hours"]) / 168
        saving = baseline * (1 - run_fraction)
    elif action == "downsize":
        smaller = settings["downsize_map"].get(row["instance_type"])
        smaller_price = prices.get(smaller) if smaller else None
        saving = baseline - smaller_price * hours if smaller_price is not None else 0.0
    else:
        saving = 0.0
    return baseline, saving


def run():
    settings = load_settings()
    recs = pd.read_csv(DATA_DIR / "recommendations.csv").fillna("")
    rows = []
    for _, r in recs.iterrows():
        baseline, saving = estimate(r, settings)
        rows.append(
            {
                "name": r["name"],
                "instance_type": r["instance_type"],
                "action": r["action"],
                "baseline_usd_month": baseline,
                "saving_usd_month": saving,
            }
        )
    out = pd.DataFrame(rows)
    out.to_csv(DATA_DIR / "savings.csv", index=False)

    base = out["baseline_usd_month"].sum()
    save = out["saving_usd_month"].sum()
    print(out.round(2).to_string(index=False))
    print(f"\nBaseline compute cost: ${base:.2f}/month")
    print(f"Estimated saving:      ${save:.2f}/month")
    if base:
        print(f"Estimated reduction:   {100 * save / base:.0f}%")


if __name__ == "__main__":
    run()