"""Tests for the p-median comparison."""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd
import pytest

from src import config, pmedian

TOY_PAIRS = pd.DataFrame(
    [
        [1.0, 10.0, np.nan],
        [5.0, 2.0, np.nan],
        [np.nan, 4.0, 1.0],
        [8.0, np.nan, 3.0],
    ],
    index=["D1", "D2", "D3", "D4"],
    columns=["S1", "S2", "S3"],
)
TOY_WEIGHTS = pd.Series({"D1": 1.0, "D2": 1.0, "D3": 1.0, "D4": 1.0})


def _objective(selection, pairs, weights, unreachable=config.PMEDIAN_UNREACHABLE_MIN):
    times = pairs[list(selection)].min(axis=1).fillna(unreachable)
    return float((weights.reindex(times.index) * times).sum() / weights.sum())


def test_pmedian_matches_brute_force_on_a_toy_instance():
    solution = pmedian.pmedian(TOY_WEIGHTS, TOY_PAIRS, 2)

    best = min(
        itertools.combinations(TOY_PAIRS.columns, 2),
        key=lambda c: _objective(c, TOY_PAIRS, TOY_WEIGHTS),
    )
    assert solution["status"] == 0
    assert set(solution["sites"]) == set(best)
    assert _objective(solution["sites"], TOY_PAIRS, TOY_WEIGHTS) == pytest.approx(
        solution["objective"], abs=1e-6
    )
    assert solution["objective"] == pytest.approx(2.5, abs=1e-6)


def test_pmedian_is_deterministic():
    first = pmedian.pmedian(TOY_WEIGHTS, TOY_PAIRS, 2)
    second = pmedian.pmedian(TOY_WEIGHTS, TOY_PAIRS, 2)

    assert set(first["sites"]) == set(second["sites"])
    assert first["objective"] == pytest.approx(second["objective"], abs=1e-9)


def test_pmedian_rejects_more_sites_than_exist():
    with pytest.raises(RuntimeError):
        pmedian.pmedian(TOY_WEIGHTS, TOY_PAIRS, 4)


def test_pmedian_stays_feasible_when_a_demand_point_has_no_site():
    pairs = TOY_PAIRS.copy()
    pairs.loc["D4"] = np.nan  # D4 reaches nothing
    solution = pmedian.pmedian(TOY_WEIGHTS, pairs, 2)

    assert solution["status"] == 0
    assert solution["uncovered_demand"] == 1
    assert len(solution["sites"]) == 2


def test_metrics_report_unreached_population():
    demand = pd.DataFrame({"demand_id": ["D1", "D2"], "pop": [100.0, 50.0]})
    pairs = pd.DataFrame(
        [[10.0, np.nan], [np.nan, np.nan]], index=["D1", "D2"], columns=["S1", "S2"]
    )
    weights = pd.Series({"D1": 1.0, "D2": 1.0})

    stats = pmedian.metrics(["S1"], pairs, weights, demand)

    assert stats["coverage15_pop_pct"] == pytest.approx(100 * 100 / 150)
    assert stats["unreached_pop"] == pytest.approx(50.0)
    assert stats["mean_min"] == pytest.approx((10.0 + config.PMEDIAN_UNREACHABLE_MIN) / 2)


@pytest.mark.skipif(not config.PMEDIAN_OUT.exists(), reason="run `python -m src.pmedian`")
def test_output_contract():
    table = pd.read_csv(config.PMEDIAN_OUT)
    required = {
        "scenario", "weighting", "N", "mean_min", "median_min", "p95_min",
        "coverage15_pop_pct", "coverage15_weight_pct", "shared_with_mclp",
        "site_ids", "uncovered_demand", "seconds", "status",
    }

    assert required <= set(table.columns)
    assert set(table["weighting"]) == {"ivnc", "population"}
    assert set(table["N"]) == set(config.PMEDIAN_N)
    assert (table["status"] == 0).all(), "every solve must be optimal"
    assert table["coverage15_pop_pct"].between(0, 100).all()
    assert (table["mean_min"] > 0).all()


@pytest.mark.skipif(not config.PMEDIAN_OUT.exists(), reason="run `python -m src.pmedian`")
def test_site_lists_and_overlap_are_consistent():
    import ast

    table = pd.read_csv(config.PMEDIAN_OUT)
    parsed = table["site_ids"].map(ast.literal_eval)

    assert (parsed.map(len) == table["N"]).all()
    assert table["shared_with_mclp"].between(0, table["N"]).all()
    assert (table["shared_with_mclp"] <= table["N"]).all()
