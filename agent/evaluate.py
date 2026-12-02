"""Compare recommendations with the ground truth and report accuracy."""
import pandas as pd

from agent.collector import DATA_DIR, ROOT


def main():
    recs = pd.read_csv(DATA_DIR / "recommendations.csv")
    truth = pd.read_csv(ROOT / "tests" / "ground_truth.csv")

    merged = truth.merge(
        recs[["name", "action"]],
        left_on="instance_name",
        right_on="name",
        how="left",
    )
    merged["correct"] = merged["expected_action"] == merged["action"]

    print(merged[["instance_name", "expected_action", "action", "correct"]].to_string(index=False))
    correct = int(merged["correct"].sum())
    total = len(merged)
    print(f"\nAccuracy: {100 * correct / total:.0f}% ({correct}/{total})")


if __name__ == "__main__":
    main()