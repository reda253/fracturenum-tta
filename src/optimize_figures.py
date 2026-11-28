"""The five optimisation figures (``plan_optimisation.md`` §9).

They read what ``src.optimize`` already wrote — no solver is called — so the
figures can be regenerated in seconds without re-running the 16-minute grid.

    python -m src.optimize_figures

Outputs, in ``data/processed/``:

* ``fig_opt_marginal.png``      coverage against N, one line per threshold
* ``fig_opt_vs_naive.png``      MCLP against capitals / largest towns / random
* ``fig_opt_sites_map.png``     the chosen sites over the IVNC
* ``fig_opt_uncovered.png``     people left out, and where there is no candidate
* ``fig_opt_no_regret.png``     sites that survive every assumption
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from src import config, maps, optimize

STRATEGY_LABELS = {
    "mclp": "Optimisé (MCLP)",
    "capitals": "Chefs-lieux de province",
    "largest_towns": "Plus grandes communes",
    "random": "Aléatoire (1 000 tirages)",
}
WEIGHTING_LABELS = {
    "ivnc": "Poids de vulnérabilité (principal)",
    "population": "Poids de population (variante)",
}


# --- inputs -----------------------------------------------------------------
def load():
    """Everything the figures need, read from the artefacts and the layers."""
    inputs = optimize.load()
    grid = pd.read_parquet(config.OPT_RESULTS)
    centres = pd.read_csv(
        config.CENTRES_SELECTED, dtype={"code_commune": str, "site_id": str}
    )
    return inputs, grid, centres


def communes_with_ivnc(inputs) -> gpd.GeoDataFrame:
    """Commune polygons with the IVNC attached."""
    communes = gpd.read_file(config.FEATURES_GPKG)
    communes["code_commune"] = communes["code_commune"].astype(str)
    if inputs.ivnc is None:
        return communes
    index = inputs.ivnc[["code_commune", "ivnc"]].copy()
    index["code_commune"] = index["code_commune"].astype(str)
    return communes.merge(index, on="code_commune", how="left")


def main_row(grid: pd.DataFrame, N: int) -> pd.Series:
    """The main scenario: main weighting, restricted set, main threshold."""
    weightings = set(grid["weighting"])
    weighting = (
        config.OPT_MAIN_WEIGHTING
        if config.OPT_MAIN_WEIGHTING in weightings
        else "population"
    )
    scenario = f"restricted_T{config.OPT_T_MAIN}_{weighting}"
    row = grid[
        (grid["scenario"] == scenario)
        & (grid["N"] == N)
        & (grid["strategy"] == "mclp")
    ]
    if row.empty:
        raise ValueError(f"no mclp row for {scenario} at N={N}")
    return row.iloc[0]


def covered_demand_ids(inputs, site_ids) -> set[str]:
    """Demand points within the main threshold of at least one chosen site."""
    site_ids = set(site_ids)
    reach = optimize.reach_sets(inputs.matrix, config.OPT_T_MAIN)
    return {i for i, sites in reach.items() if site_ids.intersection(sites)}


def _overlay_legend(ax, handles, title: str = ""):
    """Add a second legend without losing the choropleth's colour scale.

    ``ax.legend`` replaces the existing legend, which is exactly what geopandas
    drew for the classes: keep a reference and re-attach it.
    """
    existing = ax.get_legend()
    legend = ax.legend(
        handles=handles, loc="upper left", fontsize=8, title=title,
        title_fontsize=8, frameon=True, framealpha=0.9, facecolor="white",
    )
    if existing is not None:
        ax.add_artist(existing)
    return legend


# --- 1. marginal return -----------------------------------------------------
def marginal_figure(grid: pd.DataFrame, Ns=(1, 10, 20, 30)):
    weightings = [
        w
        for w in (config.OPT_MAIN_WEIGHTING, "population")
        if w in set(grid["weighting"])
    ]
    fig, axes = plt.subplots(
        1, len(weightings), figsize=(6.4 * len(weightings), 4.8),
        sharey=True, squeeze=False,
    )
    colors = plt.get_cmap("Oranges")(np.linspace(0.35, 0.95, len(config.OPT_T)))

    for panel, weighting in enumerate(weightings):
        ax = axes[0, panel]
        subset = grid[
            (grid["weighting"] == weighting)
            & (grid["candidates"] == "restricted")
            & (grid["strategy"] == "mclp")
        ]
        for color, T in zip(colors, config.OPT_T):
            line = subset[subset["T"] == T].sort_values("N")
            if line.empty:
                continue
            ax.plot(line["N"], line["coverage_pct_pop"], color=color, lw=1.8,
                    label=f"T = {T} min")
            if T == config.OPT_T_MAIN:
                at_main = line[line["N"] == config.OPT_T_MAIN + 0]
                for N in (10, 20):
                    point = line[line["N"] == N]
                    if not point.empty:
                        ax.scatter([N], point["coverage_pct_pop"], color=color,
                                   s=28, zorder=5)
                        ax.annotate(f"{point['coverage_pct_pop'].iloc[0]:.0f}%",
                                    (N, point["coverage_pct_pop"].iloc[0]),
                                    textcoords="offset points", xytext=(4, -12),
                                    fontsize=8, color="#444444")
        ax.set_title(WEIGHTING_LABELS.get(weighting, weighting), fontsize=10)
        ax.set_xlabel("Nombre de centres")
        ax.grid(alpha=0.25)
        ax.legend(fontsize=8, frameon=False, loc="lower right")
    axes[0, 0].set_ylabel("Part de la population couverte (%)")
    fig.suptitle(
        "Rendement décroissant : ce que chaque centre supplémentaire apporte",
        fontsize=12,
    )
    fig.tight_layout()
    return fig


# --- 2. optimised against naive rules ---------------------------------------
def versus_naive_figure(grid: pd.DataFrame, Ns=(10, 20)):
    weightings = set(grid["weighting"])
    weighting = (
        config.OPT_MAIN_WEIGHTING
        if config.OPT_MAIN_WEIGHTING in weightings
        else "population"
    )
    subset = grid[
        (grid["weighting"] == weighting)
        & (grid["candidates"] == "restricted")
        & (grid["T"] == config.OPT_T_MAIN)
        & (grid["N"].isin(Ns))
    ]
    pivot = subset.pivot_table(index="N", columns="strategy", values="coverage_pct_pop")
    strategies = [s for s in STRATEGY_LABELS if s in pivot.columns]

    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    width = 0.8 / len(strategies)
    positions = np.arange(len(Ns))
    colors = plt.get_cmap("Oranges")(np.linspace(0.35, 0.95, len(strategies)))

    for offset, (strategy, color) in enumerate(zip(strategies, colors)):
        values = [pivot.loc[N, strategy] for N in Ns]
        bars = ax.bar(positions + offset * width - 0.4 + width / 2, values,
                      width=width, color=color,
                      label=STRATEGY_LABELS[strategy])
        if strategy == "mclp":
            for bar, value in zip(bars, values):
                ax.annotate(f"{value:.1f}%", (bar.get_x() + bar.get_width() / 2, value),
                            textcoords="offset points", xytext=(0, 4),
                            ha="center", fontsize=9, fontweight="bold")

    best_naive = pivot[["capitals", "largest_towns", "random"]].max(axis=1)
    for position, N in enumerate(Ns):
        gain = pivot.loc[N, "mclp"] - best_naive[N]
        ax.annotate(f"gain +{gain:.1f} pts",
                    (position, max(pivot.loc[N]) + 5), ha="center",
                    fontsize=9, color="#7E2A10", fontweight="bold")

    ax.set_xticks(positions, [f"{N} centres" for N in Ns])
    ax.set_ylim(0, 100)
    ax.set_ylabel("Part de la population couverte (%)")
    ax.set_title(
        f"À budget égal, l'optimisation bat les règles intuitives "
        f"(T = {config.OPT_T_MAIN} min)",
        fontsize=11,
    )
    ax.legend(fontsize=8, frameon=False, ncol=2, loc="upper left")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    return fig


# --- 3. the chosen sites ----------------------------------------------------
def sites_map(inputs, grid: pd.DataFrame, N=10):
    communes = communes_with_ivnc(inputs)
    row = main_row(grid, N)
    chosen = list(row["site_ids"])

    sites = gpd.read_file(config.CANDIDATE_SITES).to_crs(config.CRS_METRIC)
    sites["site_id"] = sites["site_id"].astype(str)
    selected = sites[sites["site_id"].isin(chosen)]

    label = "vulnérabilité" if row["weighting"] == "ivnc" else "population"
    ax = maps.choropleth(
        communes, "ivnc",
        title=f"IVNC et {N} centres retenus (T = {config.OPT_T_MAIN} min)",
        legend_title="IVNC (0-100)",
    )
    selected.plot(ax=ax, color="#111111", markersize=52, edgecolor="white",
                  linewidth=0.9, zorder=6)
    for number, (_, site) in enumerate(selected.iterrows(), start=1):
        ax.annotate(str(number), (site.geometry.x, site.geometry.y),
                    textcoords="offset points", xytext=(5, 4),
                    fontsize=7, color="#111111", zorder=7)
    _overlay_legend(
        ax,
        [Line2D([], [], marker="o", linestyle="none", color="#111111",
                markersize=8, label=f"{N} sites retenus (poids : {label})")],
    )
    return ax.figure


# --- 4. who is left out -----------------------------------------------------
def uncovered_map(inputs, grid: pd.DataFrame, N=10):
    communes = communes_with_ivnc(inputs)
    row = main_row(grid, N)
    covered = covered_demand_ids(inputs, row["site_ids"])

    demand = inputs.demand.copy()
    demand["covered"] = demand["demand_id"].isin(covered)
    left = (
        demand.loc[~demand["covered"]]
        .groupby("code_commune")["pop"]
        .sum()
        .rename("uncovered_pop")
        .reset_index()
    )
    communes["code_commune"] = communes["code_commune"].astype(str)
    left["code_commune"] = left["code_commune"].astype(str)
    communes = communes.merge(left, on="code_commune", how="left")
    communes["uncovered_pop"] = communes["uncovered_pop"].fillna(0.0)

    ax = maps.choropleth(
        communes, "uncovered_pop",
        title=f"Population non couverte à {N} centres (T = {config.OPT_T_MAIN} min)",
        legend_title="Habitants hors de portée",
    )

    without = set(communes["code_commune"]) - set(
        gpd.read_file(config.CANDIDATE_SITES)["code_commune"].astype(str)
    )
    communes[communes["code_commune"].isin(without)].boundary.plot(
        ax=ax, color="#7E2A10", linewidth=2.0, linestyle=(0, (3, 2)), zorder=6
    )
    total = float(communes["uncovered_pop"].sum())
    _overlay_legend(
        ax,
        [Patch(facecolor="none", edgecolor="#7E2A10", linewidth=2.0,
               linestyle="--",
               label=f"Sans site candidat ({len(without)} communes)")],
        title=f"{total:,.0f} habitants hors de portée".replace(",", " "),
    )
    return ax.figure


# --- 5. no-regret -----------------------------------------------------------
def no_regret_map(inputs, centres: pd.DataFrame, N=10):
    communes = communes_with_ivnc(inputs)
    subset = centres[centres["N"] == N].drop_duplicates("site_id").copy()
    sites = gpd.read_file(config.CANDIDATE_SITES).to_crs(config.CRS_METRIC)
    sites["site_id"] = sites["site_id"].astype(str)
    subset["site_id"] = subset["site_id"].astype(str)
    sites = sites.merge(subset[["site_id", "no_regret_share"]], on="site_id",
                        how="inner")

    robust = sites[sites["no_regret_share"] >= config.OPT_NO_REGRET_SHARE]
    fragile = sites[
        (sites["no_regret_share"] < config.OPT_NO_REGRET_SHARE)
        & (sites["no_regret_share"] >= 0.25)
    ]

    ax = maps.choropleth(
        communes, "ivnc",
        title=f"Sites retenus à N = {N} : ceux qui résistent à toutes les hypothèses",
        legend_title="IVNC (0-100)",
    )
    fragile.plot(ax=ax, color="#9E9E9E", markersize=34, edgecolor="white",
                 linewidth=0.6, zorder=6)
    robust.plot(ax=ax, color="#d7191c", markersize=80, edgecolor="white",
                linewidth=1.0, zorder=7)

    _overlay_legend(
        ax,
        [
            Line2D([], [], marker="o", linestyle="none", color="#d7191c",
                   markersize=9,
                   label=f"Robuste (≥ {config.OPT_NO_REGRET_SHARE:.0%}) : {len(robust)}"),
            Line2D([], [], marker="o", linestyle="none", color="#9E9E9E",
                   markersize=7,
                   label=f"Selon les hypothèses (≥ 25 %) : {len(fragile)}"),
        ],
    )
    return ax.figure


# --- main -------------------------------------------------------------------
def main() -> None:
    inputs, grid, centres = load()
    written = []

    for name, builder in (
        ("opt_marginal", lambda: marginal_figure(grid)),
        ("opt_vs_naive", lambda: versus_naive_figure(grid)),
        ("opt_sites_map", lambda: sites_map(inputs, grid)),
        ("opt_uncovered", lambda: uncovered_map(inputs, grid)),
        ("opt_no_regret", lambda: no_regret_map(inputs, centres)),
    ):
        fig = builder()
        written.append(maps.save(fig, name))
        plt.close(fig)

    for path in written:
        print(f"  {path.name}")


if __name__ == "__main__":
    main()
