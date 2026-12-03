from agent.savings import estimate

SETTINGS = {
    "hours_per_month": 730,
    "hourly_price_usd": {"t3.micro": 0.01, "t3.small": 0.02},
    "downsize_map": {"t3.small": "t3.micro"},
    "office_hours": {"start_hour": 9, "end_hour": 19, "weekdays_only": True},
}


def row(action, itype="t3.micro"):
    return {"instance_type": itype, "action": action}


def test_decommission_saves_everything():
    base, save = estimate(row("decommission"), SETTINGS)
    assert save == base


def test_schedule_saves_the_off_hours_share():
    base, save = estimate(row("schedule"), SETTINGS)
    assert round(save / base, 3) == round(1 - 50 / 168, 3)


def test_downsize_saves_the_price_difference():
    base, save = estimate(row("downsize", "t3.small"), SETTINGS)
    assert round(save, 2) == round((0.02 - 0.01) * 730, 2)


def test_retain_saves_nothing():
    _, save = estimate(row("retain"), SETTINGS)
    assert save == 0.0