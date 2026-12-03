import json

import pandas as pd

from agent import advisor


def make_recs(tmp_path):
    pd.DataFrame(
        [{"name": "costopt-dev-idle-1", "action": "decommission"}]
    ).to_csv(tmp_path / "recommendations.csv", index=False)


def test_cannot_propose_a_different_action(tmp_path, monkeypatch):
    monkeypatch.setattr(advisor, "DATA_DIR", tmp_path)
    make_recs(tmp_path)
    result = advisor.tool_propose_action(
        {"name": "costopt-dev-idle-1", "action": "downsize", "reason": "x"}
    )
    assert "error" in result
    assert not (tmp_path / "proposals.json").exists()


def test_matching_action_is_saved_as_pending(tmp_path, monkeypatch):
    monkeypatch.setattr(advisor, "DATA_DIR", tmp_path)
    make_recs(tmp_path)
    result = advisor.tool_propose_action(
        {"name": "costopt-dev-idle-1", "action": "decommission", "reason": "idle"}
    )
    assert result["ok"] is True
    saved = json.loads((tmp_path / "proposals.json").read_text())
    assert saved["costopt-dev-idle-1"]["status"] == "pending"


def test_unknown_instance_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(advisor, "DATA_DIR", tmp_path)
    make_recs(tmp_path)
    result = advisor.tool_propose_action(
        {"name": "does-not-exist", "action": "decommission", "reason": "x"}
    )
    assert "error" in result