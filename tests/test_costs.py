"""Checks for the centre cost scenarios (src/costs.py)."""
import pandas as pd
import pytest

from src import costs


def test_both_scenarios_have_a_sourced_range():
    out = costs.costs_payload()
    assert set(out["scenarios"]) == {"new", "existing"}
    for s in out["scenarios"].values():
        assert 0 < s["low"] <= s["high"]
        assert s["n_sources"] >= 1
    assert all(src["url"].startswith("https://") for src in out["sources"])


def test_values_match_the_checked_articles():
    out = costs.costs_payload()["scenarios"]
    assert (out["new"]["low"], out["new"]["high"]) == (1_955_000, 3_000_000)
    assert out["existing"]["low"] == out["existing"]["high"] == 97_568


def test_unknown_scenario_is_refused(tmp_path):
    path = tmp_path / "c.csv"
    pd.DataFrame([{"scenario": "palace", "cost_mad": 1, "year": 2026}]).to_csv(path, index=False)
    with pytest.raises(ValueError, match="palace"):
        costs.costs_payload(path)
