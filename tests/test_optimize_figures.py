"""Smoke tests for the five optimisation figures."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd
import pytest

from src import config, optimize_figures


@pytest.fixture(scope="module")
def frames():
    if not config.OPT_RESULTS.exists():
        pytest.skip("run `python -m src.optimize` first")
    return optimize_figures.load()


def test_main_row_uses_the_main_weighting(frames):
    _, grid, _ = frames
    row = optimize_figures.main_row(grid, 10)

    assert row["weighting"] == "ivnc"
    assert row["strategy"] == "mclp"
    assert len(row["site_ids"]) == 10


def test_marginal_figure_has_one_line_per_threshold(frames):
    _, grid, _ = frames
    fig = optimize_figures.marginal_figure(grid)
    try:
        panels = [ax for ax in fig.axes if ax.get_lines()]
        assert panels
        for ax in panels:
            labels = [line.get_label() for line in ax.get_lines()]
            assert sum(label.startswith("T =") for label in labels) == len(
                config.OPT_T
            )
    finally:
        plt.close(fig)


def test_versus_naive_figure_has_a_bar_per_strategy(frames):
    _, grid, _ = frames
    fig = optimize_figures.versus_naive_figure(grid)
    try:
        bars = fig.axes[0].patches
        # two N values times four strategies
        assert len(bars) == 2 * 4
    finally:
        plt.close(fig)


def test_maps_render_with_both_legends(frames):
    from matplotlib.legend import Legend

    inputs, grid, centres = frames
    for fig in (
        optimize_figures.sites_map(inputs, grid),
        optimize_figures.no_regret_map(inputs, centres),
    ):
        try:
            legends = [
                artist
                for ax in fig.axes
                for artist in ax.get_children()
                if isinstance(artist, Legend)
            ]
            # choropleth colour scale + the overlay legend
            assert len(legends) >= 2, "the choropleth legend must survive the overlay"
        finally:
            plt.close(fig)


def test_coverage_matches_the_grid(frames):
    inputs, grid, _ = frames
    row = optimize_figures.main_row(grid, 10)
    covered = optimize_figures.covered_demand_ids(inputs, row["site_ids"])
    demand = inputs.demand
    people = float(demand.loc[demand["demand_id"].isin(covered), "pop"].sum())

    assert people == pytest.approx(float(row["covered_pop"]), rel=1e-6)
