import pandas as pd

from agent.rules import classify, compute_stats

SETTINGS = {
    "metric_period_seconds": 3600,
    "idle_cpu_percent": 5,
    "idle_network_mb_per_hour": 5,
    "low_cpu_percent": 20,
    "high_cpu_percent": 80,
    "min_data_hours": 24,
    "offhours_running_percent": 50,
    "office_hours": {
        "timezone": "Asia/Kolkata",
        "start_hour": 9,
        "end_hour": 19,
        "weekdays_only": True,
    },
}


def stats(**overrides):
    base = dict(
        hours_observed=48,
        mean_cpu=50.0,
        p95_cpu=60.0,
        max_cpu=70.0,
        network_mb_per_hour=50.0,
        offhours_running_pct=0.0,
    )
    base.update(overrides)
    return base


def test_idle_server_is_decommissioned():
    action, _ = classify(
        stats(mean_cpu=1.0, p95_cpu=2.0, network_mb_per_hour=0.1), "always-on", SETTINGS
    )
    assert action == "decommission"


def test_low_cpu_with_traffic_is_downsized():
    action, _ = classify(
        stats(mean_cpu=12.0, p95_cpu=20.0, network_mb_per_hour=40.0), "always-on", SETTINGS
    )
    assert action == "downsize"


def test_healthy_server_is_retained():
    action, _ = classify(stats(mean_cpu=45.0), "always-on", SETTINGS)
    assert action == "retain"


def test_overloaded_server_is_upsized():
    action, _ = classify(stats(mean_cpu=92.0, p95_cpu=99.0), "always-on", SETTINGS)
    assert action == "upsize"


def test_spiky_low_average_is_retained():
    action, _ = classify(stats(mean_cpu=10.0, p95_cpu=95.0), "always-on", SETTINGS)
    assert action == "retain"


def test_office_hours_server_running_at_night_is_scheduled():
    action, _ = classify(
        stats(mean_cpu=1.0, network_mb_per_hour=0.1, offhours_running_pct=100.0),
        "office-hours",
        SETTINGS,
    )
    assert action == "schedule"


def test_office_hours_server_already_stopped_at_night_is_not_scheduled():
    action, _ = classify(
        stats(mean_cpu=45.0, offhours_running_pct=0.0), "office-hours", SETTINGS
    )
    assert action != "schedule"


def test_too_little_data_is_not_judged():
    action, _ = classify(stats(hours_observed=3), "always-on", SETTINGS)
    assert action == "insufficient_data"


def test_mean_cpu_matches_equation_1():
    df = pd.DataFrame(
        {
            "timestamp": pd.date_range("2026-12-01 00:00", periods=3, freq="h", tz="UTC"),
            "cpu_percent": [10.0, 20.0, 30.0],
            "network_in_bytes": [0, 0, 0],
            "network_out_bytes": [0, 0, 0],
        }
    )
    result = compute_stats(df, SETTINGS)
    assert result["mean_cpu"] == 20.0