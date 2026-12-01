"""p-median comparison: minimise average travel time, not threshold coverage.

Decisions are locked in ``docs/plan_optimisation.md`` §12 (30 Nov 2026):

* the same **231 restricted** candidate sites as the MCLP main run;
* the 3 434 settlement clusters, weight ``pop × IVNC / 100``;
* weightings vulnerability (main) and population (variant);
* N = 10 and 20;
* only pairs ≤ 90 min; demand with no pair gets a constant **M = 120 min**
  penalty, and its count is reported rather than hidden;
* exact MILP solved by **HiGHS** through ``scipy.optimize.milp``.

Why it exists: MCLP answers "is it reachable within 15 minutes"; p-median
answers "how far, on average". The two networks share few buildings, which is
the point — the choice of objective is a policy decision.

Run: ``python -m src.pmedian``. It reads the MCLP artefacts but never writes
them.
"""
from __future__ import annotations

import argparse
import ast
import time

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp

from src import config, optimize

COVERAGE_MIN = 15.0


# --- inputs -----------------------------------------------------------------
def restricted_sites(inputs) -> list[str]:
    """The 231 candidate sites used by the MCLP main run."""
    restricted = optimize.restrict_candidates(
        inputs.candidates, inputs.demand, inputs.matrix
    )
    return sorted(restricted["site_id"].astype(str))


def pairs_wide(inputs, site_ids) -> pd.DataFrame:
    """Demand × site minutes; NaN when the pair is above the 90-minute limit."""
    matrix = inputs.matrix[inputs.matrix["site_id"].isin(site_ids)]
    wide = matrix.pivot_table(index="demand_id", columns="site_id", values="minutes")
    demand_ids = inputs.demand["demand_id"].astype(str)
    return wide.reindex(index=demand_ids, columns=list(site_ids))


# --- model ------------------------------------------------------------------
def pmedian(
    weights: pd.Series,
    pairs: pd.DataFrame,
    N: int,
    unreachable_min: float = config.PMEDIAN_UNREACHABLE_MIN,
    time_limit: int = config.PMEDIAN_TIME_LIMIT,
) -> dict:
    """Exact p-median on the sparse reachable pairs.

    Minimise ``Σ w_i t_ij y_ij`` subject to ``Σ_j y_ij = 1``, ``y_ij <= x_j``
    and ``Σ_j x_j = N``. ``y`` stays continuous: with binary ``x`` and positive
    costs the assignment LP is integral, exactly as in MCLP.
    """
    sites = [str(s) for s in pairs.columns]
    site_pos = {s: k for k, s in enumerate(sites)}
    n_sites = len(sites)

    long = pairs.stack().rename("minutes").reset_index()
    long.columns = ["demand_id", "site_id", "minutes"]
    long["demand_id"] = long["demand_id"].astype(str)
    long["site_id"] = long["site_id"].astype(str)

    demand_all = [str(d) for d in pairs.index]
    weights = weights.reindex(demand_all).astype("float64")
    total_weight = float(weights.sum())

    covered = list(pd.unique(long["demand_id"]))
    uncovered = [d for d in demand_all if d not in set(covered)]

    n_pairs = len(long)
    n_demand = len(demand_all)
    demand_pos = {d: k for k, d in enumerate(demand_all)}
    rows = long["demand_id"].map(demand_pos).to_numpy()
    pair_index = np.arange(n_pairs)
    pair_weight = weights.reindex(long["demand_id"]).to_numpy(dtype="float64")
    minutes = long["minutes"].to_numpy(dtype="float64")

    # variables: x (n_sites, binary), y (n_pairs, continuous), u (n_demand, continuous)
    # u_i is the share of demand left unassigned, charged at M; it keeps the
    # model feasible when a commune's only sites are not among the N chosen.
    u_index = n_sites + n_pairs + np.arange(n_demand)
    c = np.concatenate([
        np.zeros(n_sites),
        pair_weight * minutes / total_weight,
        float(unreachable_min) * weights.to_numpy(dtype="float64") / total_weight,
    ])

    n_vars = n_sites + n_pairs + n_demand
    assignment = sparse.coo_matrix(
        (
            np.concatenate([np.ones(n_pairs), np.ones(n_demand)]),
            (
                np.concatenate([rows, np.arange(n_demand)]),
                np.concatenate([n_sites + pair_index, u_index]),
            ),
        ),
        shape=(n_demand, n_vars),
    ).tocsr()

    site_index = long["site_id"].map(site_pos).to_numpy()  # x columns are 0..n_sites-1
    linking = sparse.coo_matrix(
        (
            np.concatenate([np.ones(n_pairs), -np.ones(n_pairs)]),
            (
                np.concatenate([pair_index, pair_index]),
                np.concatenate([n_sites + pair_index, site_index]),
            ),
        ),
        shape=(n_pairs, n_vars),
    ).tocsr()

    cardinality = sparse.csr_matrix(
        (np.ones(n_sites), (np.zeros(n_sites), np.arange(n_sites))),
        shape=(1, n_vars),
    )

    integrality = np.concatenate([np.ones(n_sites), np.zeros(n_pairs + n_demand)])
    bounds = Bounds(np.zeros(n_vars), np.ones(n_vars))

    start = time.perf_counter()
    result = milp(
        c=c,
        constraints=[
            LinearConstraint(assignment, 1.0, 1.0),
            LinearConstraint(linking, -np.inf, 0.0),
            LinearConstraint(cardinality, N, N),
        ],
        integrality=integrality,
        bounds=bounds,
        options={"time_limit": time_limit, "disp": False},
    )
    seconds = time.perf_counter() - start

    if result.x is None:
        raise RuntimeError(f"p-median found no solution for N={N}: {result.message}")

    chosen = [sites[k] for k in range(n_sites) if result.x[k] > 0.5]
    if len(chosen) != N:
        raise RuntimeError(f"p-median returned {len(chosen)} sites for N={N}")

    return {
        "sites": chosen,
        "objective": float(result.fun),  # includes the uncovered penalty
        "seconds": seconds,
        "status": int(result.status),  # 0 = optimal
        "message": str(result.message),
        "uncovered_demand": len(uncovered),
    }


# --- evaluation -------------------------------------------------------------
def _weighted_quantile(values, weights, q: float) -> float:
    order = np.argsort(values)
    v = np.asarray(values)[order]
    w = np.asarray(weights)[order]
    cumulative = np.cumsum(w) / w.sum()
    return float(v[min(np.searchsorted(cumulative, q), len(v) - 1)])


def reached_ids(chosen, pairs: pd.DataFrame) -> set[str]:
    """Demand points with at least one chosen site inside the matrix limit."""
    times = pairs[list(chosen)].min(axis=1)
    return set(times.index[times.notna()])


def mean_on(chosen, pairs: pd.DataFrame, weights: pd.Series,
            demand_ids) -> float:
    """Weighted mean travel time on an explicit demand subset (all reached)."""
    ids = list(demand_ids)
    times = pairs[list(chosen)].min(axis=1).reindex(ids)
    w = weights.reindex(ids).astype("float64")
    return float((w * times).sum() / w.sum())


def reached_share(chosen, pairs: pd.DataFrame, demand: pd.DataFrame) -> float:
    """Share of population with at least one chosen site inside the limit."""
    reached = reached_ids(chosen, pairs)
    pop = demand.set_index("demand_id")["pop"]
    return float(100 * pop.reindex(sorted(reached)).sum() / pop.sum())


def metrics(
    chosen,
    pairs: pd.DataFrame,
    weights: pd.Series,
    demand: pd.DataFrame,
    unreachable_min: float = config.PMEDIAN_UNREACHABLE_MIN,
) -> dict:
    """Average, median, P95 and 15-minute coverage of a chosen set."""
    times = pairs[list(chosen)].min(axis=1)
    demand_ids = times.index
    pop = demand.set_index("demand_id")["pop"].reindex(demand_ids).astype("float64")
    w = weights.reindex(demand_ids).astype("float64")

    filled = times.fillna(unreachable_min)
    reached = times.notna()

    return {
        "mean_min": float((w * filled).sum() / w.sum()),
        # over demand with a site within the matrix limit only: independent of M
        "mean_min_reached": (
            float((w[reached] * times[reached]).sum() / w[reached].sum())
            if reached.any() else float("nan")
        ),
        "reached_pop_pct": float(100 * pop[reached].sum() / pop.sum()),
        "median_min": _weighted_quantile(filled.to_numpy(), w.to_numpy(), 0.50),
        "p95_min": _weighted_quantile(filled.to_numpy(), w.to_numpy(), 0.95),
        "coverage15_pop_pct": float(100 * pop[times <= COVERAGE_MIN].sum() / pop.sum()),
        "coverage15_weight_pct": float(
            100 * w[times <= COVERAGE_MIN].sum() / w.sum()
        ),
        "unreached_pop": float(pop[times.isna()].sum()),
    }


def mclp_sites(grid: pd.DataFrame, weighting: str, N: int) -> list[str]:
    """The MCLP recommendation at the same weighting and N, for comparison."""
    row = grid[
        (grid["strategy"] == "mclp")
        & (grid["candidates"] == "restricted")
        & (grid["T"] == config.OPT_T_MAIN)
        & (grid["weighting"] == weighting)
        & (grid["N"] == N)
    ]
    if row.empty:
        raise ValueError(f"no MCLP row for {weighting} at N={N}: run src.optimize first")
    return [str(s) for s in row.iloc[0]["site_ids"]]


# --- figure -----------------------------------------------------------------
def figure(csv_path=None) -> None:
    """The same IVNC map with both networks: MCLP dots, p-median diamonds."""
    import geopandas as gpd

    from src import maps, optimize_figures as figs

    inputs = optimize.load()
    table = pd.read_csv(csv_path or config.PMEDIAN_OUT)
    main_weighting = optimize.main_weighting(inputs.ivnc)
    row = table[(table["weighting"] == main_weighting) & (table["N"] == 10)]
    if row.empty:
        row = table[table["N"] == 10].iloc[[0]]
    row = row.iloc[0]
    communes = figs.communes_with_ivnc(inputs)
    grid = pd.read_parquet(config.OPT_RESULTS)
    reference = set(mclp_sites(grid, row["weighting"], 10))
    chosen = set(ast.literal_eval(row["site_ids"]))
    shared = reference & chosen

    sites = gpd.read_file(config.CANDIDATE_SITES).to_crs(config.CRS_METRIC)
    sites["site_id"] = sites["site_id"].astype(str)

    ax = maps.choropleth(
        communes, "ivnc",
        title=(
            "Deux objectifs, deux réseaux (N = 10, "
            + ("pondération vulnérabilité)" if row["weighting"] == "ivnc" else "pondération population)")
        ),
        legend_title="IVNC (0-100)",
    )
    sites[sites["site_id"].isin(reference - shared)].plot(
        ax=ax, marker="o", color="#111111", markersize=46,
        edgecolor="white", linewidth=0.8, zorder=6,
    )
    sites[sites["site_id"].isin(chosen - shared)].plot(
        ax=ax, marker="D", color="#d7191c", markersize=48,
        edgecolor="white", linewidth=0.8, zorder=7,
    )
    sites[sites["site_id"].isin(shared)].plot(
        ax=ax, marker="D", color="#111111", markersize=62,
        edgecolor="#d7191c", linewidth=1.6, zorder=8,
    )

    from matplotlib.lines import Line2D

    figs._overlay_legend(
        ax,
        [
            Line2D([], [], marker="o", linestyle="none", color="#111111",
                   markersize=8,
                   label=f"MCLP seul — {len(reference - shared)} "
                         f"({row['mclp_coverage15_pop_pct']:.1f} % à 15 min)"),
            Line2D([], [], marker="D", linestyle="none", color="#d7191c",
                   markersize=7,
                   label=f"p-median seul — {len(chosen - shared)} "
                         f"({row['coverage15_pop_pct']:.1f} % à 15 min)"),
            Line2D([], [], marker="D", linestyle="none", markerfacecolor="#111111",
                   markeredgecolor="#d7191c", markersize=8,
                   label=f"Communs ({len(shared)})"),
        ],
    )
    maps.save(ax.figure, "opt_pmedian")
    import matplotlib.pyplot as plt

    plt.close(ax.figure)


# --- main -------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--figure-only", action="store_true",
                        help="redraw the figure from an existing CSV, no solve")
    args = parser.parse_args()
    if args.figure_only:
        figure()
        return

    inputs = optimize.load()
    site_ids = restricted_sites(inputs)
    pairs = pairs_wide(inputs, site_ids)
    grid = pd.read_parquet(config.OPT_RESULTS)

    main_weighting = optimize.main_weighting(inputs.ivnc)
    weightings = (main_weighting,) + tuple(
        w for w in optimize.available_weightings(inputs.ivnc) if w != main_weighting
    )

    rows = []
    for weighting in weightings:
        weights = optimize.demand_weights(inputs.demand, inputs.ivnc, how=weighting)
        for N in config.PMEDIAN_N:
            solution = pmedian(weights, pairs, N)
            stats = metrics(solution["sites"], pairs, weights, inputs.demand)
            reference = mclp_sites(grid, weighting, N)
            shared = len(set(solution["sites"]) & set(reference))
            # the MCLP network scored on the same two metrics, so the report's
            # comparison is reproducible from this CSV alone
            reference_stats = metrics(reference, pairs, weights, inputs.demand)
            # the honest comparison: both networks scored on the demand they
            # BOTH reach, so neither is flattered by what it leaves out
            common = reached_ids(solution["sites"], pairs) & reached_ids(reference, pairs)
            mean_common = mean_on(solution["sites"], pairs, weights, common)
            mclp_mean_common = mean_on(reference, pairs, weights, common)

            rows.append(
                {
                    "scenario": f"restricted_pmedian_{weighting}",
                    "weighting": weighting,
                    "N": N,
                    **stats,
                    "mclp_mean_min": reference_stats["mean_min"],
                    "mclp_mean_min_reached": reference_stats["mean_min_reached"],
                    "mclp_reached_pop_pct": reached_share(reference, pairs, inputs.demand),
                    "mean_min_common": mean_common,
                    "mclp_mean_min_common": mclp_mean_common,
                    "common_pop_pct": float(
                        100 * inputs.demand.set_index("demand_id")["pop"]
                        .reindex(sorted(common)).sum()
                        / inputs.demand["pop"].sum()
                    ),
                    "mclp_coverage15_pop_pct": reference_stats["coverage15_pop_pct"],
                    "shared_with_mclp": shared,
                    "site_ids": solution["sites"],
                    "uncovered_demand": solution["uncovered_demand"],
                    "seconds": solution["seconds"],
                    "status": solution["status"],
                }
            )
            print(
                f"  {weighting:10} N={N:2d}  mean {stats['mean_min']:5.1f} min · "
                f"15-min coverage {stats['coverage15_pop_pct']:5.1f}% · "
                f"shared {shared}/{N} · {solution['seconds']:5.1f} s · "
                f"status {solution['status']}"
            )

    frame = pd.DataFrame(rows)
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    frame.to_csv(config.PMEDIAN_OUT, index=False)
    print(f"wrote {config.PMEDIAN_OUT} ({len(frame)} rows)")
    figure()


if __name__ == "__main__":
    main()
