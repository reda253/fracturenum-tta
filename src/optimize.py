"""Optimisation step (MCLP / LSCP) of the FractureNum TTA pipeline.

Phase 1: load the accessibility outputs and prove their shape before any model
runs. The numbers below are regression guards frozen from the accessibility
layer (M4). They fail loudly instead of letting a changed upstream file quietly
change which centres we recommend.
"""
from __future__ import annotations

import argparse
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from src import config

# --- expectations frozen from the accessibility layer (M4, PR #3) -----------
EXPECTED_DEMAND_POINTS = 3_434
EXPECTED_DEMAND_POP = 3_836_146  # 95.2% of POP_TOTAL_TTA: clusters < 50 people dropped
EXPECTED_CANDIDATES = 1_229
EXPECTED_MATRIX_PAIRS = 991_800  # only pairs within TT_LIMIT_MIN
EXPECTED_UNREACHABLE_DEMAND = 3  # demand points with no site within 90 min
EXPECTED_COMMUNES_WITHOUT_CANDIDATE = 11
EXPECTED_UNNAMED_CANDIDATES = 19  # OSM features with no name; legal, reported later
EXPECTED_CLASSES = frozenset({"school_any", "post", "youth_community", "library", "admin"})

# The restricted candidate set: real places that could host a centre.
EXPECTED_RESTRICTED_SITES = 231
EXPECTED_RESTRICTED_NON_SCHOOL = 103
EXPECTED_RESTRICTED_SCHOOLS = 128  # one per commune that has a school (7 of 135 do not)
RESTRICTED_ALWAYS_CLASSES = tuple(c for c in config.CANDIDATE_CLASSES if c != "school_any")

# Coverage ceilings measured on the accessibility matrix (M4, PR #3): percent of
# the 3,836,146 demand people with at least one candidate within T minutes.
# The restricted figures are tied to the candidate set, so they move when the
# school rule changes (86.3 -> 86.76 on 25 Nov, reach-based schools).
CEILING_ALL_SITES = {15: 88.93, 30: 97.59, 45: 99.55, 60: 99.93}
CEILING_RESTRICTED = {15: 86.76, 30: 96.68}

DEMAND_COLUMNS = ("demand_id", "cluster_id", "code_commune", "pop", "node", "walk_min")
CANDIDATE_COLUMNS = ("site_id", "class", "code_commune", "name")
MATRIX_COLUMNS = ("demand_id", "site_id", "minutes")
FEATURE_COLUMNS = ("code_commune", "province", "is_rural", "pop_2024")


@dataclass(frozen=True)
class Inputs:
    """Everything the optimisation reads, loaded once."""

    demand: gpd.GeoDataFrame
    candidates: gpd.GeoDataFrame
    matrix: pd.DataFrame
    features: gpd.GeoDataFrame
    ivnc: pd.DataFrame | None  # absent until src.index lands


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(f"optimize input check failed: {message}")


def _check_columns(name: str, frame: pd.DataFrame, columns) -> None:
    missing = [c for c in columns if c not in frame.columns]
    _require(not missing, f"{name} is missing columns {missing}")


def _check_crs(name: str, frame: gpd.GeoDataFrame) -> None:
    _require(frame.crs is not None, f"{name} has no CRS")
    _require(
        frame.crs.to_string() == config.CRS_METRIC,
        f"{name} is in {frame.crs.to_string()}, expected {config.CRS_METRIC}",
    )


def check_inputs(inputs: Inputs) -> dict[str, float]:
    """Assert the accessible inputs are the ones the plan was written against.

    Returns a summary dict so ``main`` can print the figures it checked.
    """
    demand, candidates, matrix, features = (
        inputs.demand,
        inputs.candidates,
        inputs.matrix,
        inputs.features,
    )

    # --- commune reference ------------------------------------------------
    _check_columns("features", features, FEATURE_COLUMNS)
    _check_crs("features", features)
    _require(
        len(features) == config.N_COMMUNES,
        f"features has {len(features)} rows, expected {config.N_COMMUNES}",
    )
    _require(features["code_commune"].is_unique, "features has duplicate code_commune")
    _require(
        features["code_commune"].map(lambda v: isinstance(v, str)).all(),
        "code_commune must be text everywhere (Tanger is 1511010, 7 digits)",
    )
    known_communes = set(features["code_commune"])

    # --- demand points ----------------------------------------------------
    _check_columns("demand", demand, DEMAND_COLUMNS)
    _check_crs("demand", demand)
    _require(
        len(demand) == EXPECTED_DEMAND_POINTS,
        f"demand has {len(demand)} points, expected {EXPECTED_DEMAND_POINTS}",
    )
    _require(demand["demand_id"].is_unique, "demand has duplicate demand_id")
    _require(demand["pop"].notna().all(), "demand has NaN population")
    _require((demand["pop"] > 0).all(), "demand has a non-positive population")
    _require(demand["walk_min"].notna().all(), "demand has NaN walk_min")
    _require((demand["walk_min"] >= 0).all(), "demand has a negative walk_min")

    demand_pop = float(demand["pop"].sum())
    _require(
        abs(demand_pop - EXPECTED_DEMAND_POP) < 0.5,
        f"demand population is {demand_pop:,.0f}, expected {EXPECTED_DEMAND_POP:,}",
    )

    unknown = set(demand["code_commune"]) - known_communes
    _require(not unknown, f"demand references unknown communes {sorted(unknown)[:5]}")

    # --- candidate sites --------------------------------------------------
    _check_columns("candidates", candidates, CANDIDATE_COLUMNS)
    _check_crs("candidates", candidates)
    _require(
        len(candidates) == EXPECTED_CANDIDATES,
        f"candidates has {len(candidates)} sites, expected {EXPECTED_CANDIDATES}",
    )
    _require(candidates["site_id"].is_unique, "candidates has duplicate site_id")
    classes = set(candidates["class"])
    _require(
        classes == set(EXPECTED_CLASSES),
        f"candidate classes are {sorted(classes)}, expected {sorted(EXPECTED_CLASSES)}",
    )

    unknown = set(candidates["code_commune"]) - known_communes
    _require(not unknown, f"candidates reference unknown communes {sorted(unknown)[:5]}")

    unnamed = int(candidates["name"].isna().sum())
    _require(
        unnamed == EXPECTED_UNNAMED_CANDIDATES,
        f"{unnamed} unnamed candidates, expected {EXPECTED_UNNAMED_CANDIDATES}",
    )

    # --- travel matrix ----------------------------------------------------
    _check_columns("matrix", matrix, MATRIX_COLUMNS)
    extra = [c for c in matrix.columns if c not in MATRIX_COLUMNS]
    _require(not extra, f"matrix has unexpected columns {extra}")
    _require(
        len(matrix) == EXPECTED_MATRIX_PAIRS,
        f"matrix has {len(matrix)} pairs, expected {EXPECTED_MATRIX_PAIRS}",
    )
    _require(not matrix["minutes"].isna().any(), "matrix has NaN minutes")
    _require((matrix["minutes"] >= 0).all(), "matrix has negative minutes")
    _require(
        (matrix["minutes"] <= config.TT_LIMIT_MIN).all(),
        f"matrix has pairs above the {config.TT_LIMIT_MIN} min limit",
    )
    _require(
        not matrix.duplicated(subset=["demand_id", "site_id"]).any(),
        "matrix has duplicate (demand_id, site_id) pairs",
    )

    demand_ids = set(demand["demand_id"])
    site_ids = set(candidates["site_id"])
    unknown = set(matrix["demand_id"]) - demand_ids
    _require(not unknown, f"matrix references unknown demand ids {sorted(unknown)[:5]}")
    unknown = set(matrix["site_id"]) - site_ids
    _require(not unknown, f"matrix references unknown site ids {sorted(unknown)[:5]}")

    unreachable = len(demand_ids - set(matrix["demand_id"]))
    _require(
        unreachable == EXPECTED_UNREACHABLE_DEMAND,
        f"{unreachable} demand points reach no site, expected {EXPECTED_UNREACHABLE_DEMAND}",
    )

    without_candidate = len(known_communes - set(candidates["code_commune"]))
    _require(
        without_candidate == EXPECTED_COMMUNES_WITHOUT_CANDIDATE,
        f"{without_candidate} communes have no candidate site, "
        f"expected {EXPECTED_COMMUNES_WITHOUT_CANDIDATE}",
    )

    # --- index, once it exists -------------------------------------------
    if inputs.ivnc is not None:
        _check_columns("ivnc", inputs.ivnc, ("code_commune", "ivnc"))
        _require(
            len(inputs.ivnc) == config.N_COMMUNES,
            f"ivnc has {len(inputs.ivnc)} rows, expected {config.N_COMMUNES}",
        )
        _require(inputs.ivnc["code_commune"].is_unique, "ivnc has duplicate code_commune")
        _require(
            inputs.ivnc["code_commune"].map(lambda v: isinstance(v, str)).all(),
            "ivnc code_commune must be text",
        )
        values = inputs.ivnc["ivnc"]
        _require(values.notna().all(), "ivnc has NaN scores")
        _require(
            values.between(0, 100).all(),
            f"ivnc outside [0, 100]: {values.min()}..{values.max()}",
        )
        unknown = set(inputs.ivnc["code_commune"]) - known_communes
        _require(not unknown, f"ivnc references unknown communes {sorted(unknown)[:5]}")

    return {
        "communes": len(features),
        "demand_points": len(demand),
        "demand_pop": demand_pop,
        "candidates": len(candidates),
        "matrix_pairs": len(matrix),
        "unreachable_demand": unreachable,
        "communes_without_candidate": without_candidate,
        "unnamed_candidates": unnamed,
        "ivnc": inputs.ivnc is not None,
    }


def load() -> Inputs:
    """Read the accessibility outputs and the reference table."""
    inputs = Inputs(
        demand=gpd.read_file(config.DEMAND_POINTS),
        candidates=gpd.read_file(config.CANDIDATE_SITES),
        matrix=pd.read_parquet(config.TRAVEL_MATRIX),
        features=gpd.read_file(config.FEATURES_GPKG),
        ivnc=(
            pd.read_csv(config.IVNC_RESULTS, dtype={"code_commune": str})
            if config.IVNC_RESULTS.exists()
            else None
        ),
    )
    check_inputs(inputs)
    return inputs


def available_weightings(ivnc: pd.DataFrame | None) -> tuple[str, ...]:
    """Weightings that can actually be computed with what we have.

    Until ``ivnc_results.csv`` exists there is no vulnerability score, so the
    scenario grid must not advertise an ``ivnc`` run it cannot do.
    """
    return ("population", "ivnc") if ivnc is not None else ("population",)


def main_weighting(ivnc: pd.DataFrame | None) -> str:
    """The weighting the recommendation is made with.

    Vulnerability by policy (``config.OPT_MAIN_WEIGHTING``), population when
    the index is not on disk. The grid always keeps both, so the variant stays
    visible rather than disappearing.
    """
    return (
        config.OPT_MAIN_WEIGHTING
        if config.OPT_MAIN_WEIGHTING in available_weightings(ivnc)
        else "population"
    )


def demand_weights(
    demand: gpd.GeoDataFrame,
    ivnc: pd.DataFrame | None = None,
    how: str = "ivnc",
) -> pd.Series:
    """Weight of each demand point, indexed by ``demand_id``.

    ``population`` reproduces the accessibility layer's population total.
    ``ivnc`` scales it by the commune score (0-100), so a person in a
    vulnerable commune counts more. Passing ``how="ivnc"`` without the index is
    an error, never a silent fallback: a scenario labelled "vulnerability"
    must not secretly run on population.
    """
    pop = demand.set_index("demand_id")["pop"].astype("float64")

    if how == "population":
        weights = pop.copy()
    elif how == "ivnc":
        if ivnc is None:
            raise ValueError(
                "demand_weights(how='ivnc') needs ivnc_results.csv; "
                "run `python -m src.index` first, or ask for how='population'"
            )
        scores = ivnc.set_index("code_commune")["ivnc"].astype("float64")
        commune = demand.set_index("demand_id")["code_commune"]
        missing = sorted(set(commune) - set(scores.index))
        _require(not missing, f"the index has no score for communes {missing[:5]}")
        weights = pop * commune.map(scores) / 100.0
    else:
        raise ValueError(f"unknown weighting {how!r}; expected 'population' or 'ivnc'")

    _require(weights.notna().all(), "demand weights contain NaN")
    _require((weights > 0).all(), "demand weights must be positive")

    if how == "population":
        total = float(weights.sum())
        _require(
            abs(total - EXPECTED_DEMAND_POP) < 0.5,
            f"population weights sum to {total:,.0f}, expected {EXPECTED_DEMAND_POP:,}",
        )

    return weights.rename(f"weight_{how}")


def restrict_candidates(
    candidates: gpd.GeoDataFrame,
    demand: gpd.GeoDataFrame,
    matrix: pd.DataFrame,
    T: float = config.OPT_T_MAIN,
) -> gpd.GeoDataFrame:
    """The 231 realistic host sites: every non-school candidate, one school per commune.

    The school is the one that reaches the most people within ``T`` minutes,
    ties going to the lowest ``site_id``. Choosing by ``site_id`` alone follows
    OSM order and picks an arbitrary building; choosing by reachable population
    puts the centre where people actually are.

    Seven of the 135 communes with a candidate have no school in OSM, so the
    set holds 128 schools, not 135. That gap is a limitation of OSM in rural
    areas, not a modelling choice.
    """
    hosts = candidates[candidates["class"].isin(RESTRICTED_ALWAYS_CLASSES)]

    pairs = matrix.loc[matrix["minutes"] <= T, ["demand_id", "site_id"]].merge(
        demand[["demand_id", "pop"]], on="demand_id", how="left"
    )
    reachable_pop = pairs.groupby("site_id")["pop"].sum()

    schools = candidates[candidates["class"].eq("school_any")].copy()
    schools["reachable_pop"] = schools["site_id"].map(reachable_pop).fillna(0.0)
    one_school = schools.sort_values(
        ["code_commune", "reachable_pop", "site_id"],
        ascending=[True, False, True],
        kind="stable",
    ).drop_duplicates("code_commune", keep="first")

    restricted = pd.concat([hosts, one_school], ignore_index=True).sort_values(
        "site_id", kind="stable"
    )

    n_non_school = int((restricted["class"] != "school_any").sum())
    n_school = int((restricted["class"] == "school_any").sum())

    _require(
        len(restricted) == EXPECTED_RESTRICTED_SITES,
        f"restricted set has {len(restricted)} sites, expected {EXPECTED_RESTRICTED_SITES}",
    )
    _require(
        n_non_school == EXPECTED_RESTRICTED_NON_SCHOOL,
        f"restricted set has {n_non_school} host sites, expected {EXPECTED_RESTRICTED_NON_SCHOOL}",
    )
    _require(
        n_school == EXPECTED_RESTRICTED_SCHOOLS,
        f"restricted set has {n_school} schools, expected {EXPECTED_RESTRICTED_SCHOOLS}",
    )
    _require(restricted["site_id"].is_unique, "restricted set has duplicate site_id")
    _require(
        restricted["code_commune"].map(type).eq(str).all(),
        "restricted set must keep code_commune as text",
    )

    return gpd.GeoDataFrame(
        restricted, geometry="geometry", crs=candidates.crs
    ).reset_index(drop=True)


def reach_sets(
    matrix: pd.DataFrame,
    T: float,
    demand_ids=None,
    site_ids=None,
    walk: pd.Series | None = None,
) -> dict[str, list[str]]:
    """``N_i``: the candidate sites within ``T`` minutes of each demand point.

    Built with one filter and one ``groupby`` on the sparse matrix, never a
    dense 3,434 x 1,229 frame. Demand points with no site are absent from the
    result (they can never be covered); sites reaching nobody simply never
    appear in a value.

    ``walk`` is an optional per-demand-point extra in minutes (``walk_min``),
    indexed by ``demand_id``. It is a sensitivity variant: the main run is by
    car, as in the accessibility layer.
    """
    _require(T > 0, f"T must be positive, got {T}")

    pairs = matrix[matrix["minutes"] <= T]
    if site_ids is not None:
        pairs = pairs[pairs["site_id"].isin(set(site_ids))]
    if demand_ids is not None:
        pairs = pairs[pairs["demand_id"].isin(set(demand_ids))]

    if walk is not None:
        extra = pairs["demand_id"].map(walk)
        _require(
            not extra.isna().any(),
            "walk is missing a demand_id present in the matrix",
        )
        pairs = pairs[(pairs["minutes"] + extra) <= T]

    if pairs.empty:
        return {}

    reach = (
        pairs.groupby("demand_id", sort=True)["site_id"]
        .agg(lambda ids: sorted(ids.unique()))
        .to_dict()
    )
    return reach


def coverage_stats(
    demand: gpd.GeoDataFrame,
    reach: dict[str, list[str]],
    weights: pd.Series | None = None,
) -> dict[str, float]:
    """Coverage of a chosen set, under both denominators.

    ``coverage_pct`` is the share of the **demand weight** (the objective, as
    the contract defines it) when weights are given, and the share of the
    population otherwise. ``coverage_pct_pop`` is always the share of people:
    the two differ as soon as the weighting is not population, and mixing them
    across strategies silently flatters or penalises the baselines.
    """
    covered = demand["demand_id"].isin(reach)
    total_pop = float(demand["pop"].sum())
    covered_pop = float(demand.loc[covered, "pop"].sum())

    stats = {
        "covered_pop": covered_pop,
        "coverage_pct_pop": 100 * covered_pop / total_pop if total_pop else 0.0,
        "covered_points": int(covered.sum()),
    }
    if weights is not None:
        total_weight = float(weights.sum())
        covered_weight = float(weights.reindex(demand.loc[covered, "demand_id"]).sum())
        stats["covered_weight"] = covered_weight
        stats["coverage_pct"] = (
            100 * covered_weight / total_weight if total_weight else 0.0
        )
    else:
        stats["coverage_pct"] = stats["coverage_pct_pop"]
    return stats


def ceiling_table(
    demand: gpd.GeoDataFrame,
    matrix: pd.DataFrame,
    site_ids=None,
    thresholds=config.OPT_T,
) -> pd.DataFrame:
    """Coverage reachable by *all* candidates, per threshold. The upper bound."""
    rows = []
    for T in thresholds:
        reach = reach_sets(matrix, T, site_ids=site_ids)
        stats = coverage_stats(demand, reach)
        rows.append(
            {
                "T": T,
                "covered_pop": stats["covered_pop"],
                "coverage_pct": stats["coverage_pct_pop"],
            }
        )
    return pd.DataFrame(rows)


def restrict_reach(
    chosen, reach: dict[str, list[str]]
) -> dict[str, list[str]]:
    """Keep only the demand points covered by at least one chosen site."""
    chosen = set(chosen)
    return {i: sites for i, sites in reach.items() if chosen.intersection(sites)}


def coverage_of(
    chosen,
    reach: dict[str, list[str]],
    demand: gpd.GeoDataFrame,
    weights: pd.Series | None = None,
) -> dict[str, float]:
    """Coverage produced by a specific set of sites."""
    return coverage_stats(demand, restrict_reach(chosen, reach), weights)


@dataclass(frozen=True)
class Solution:
    """A chosen site set plus the solver diagnostics the outputs must record."""

    sites: tuple[str, ...]
    objective: float
    seconds: float
    status: str
    gap: float | None


def _order_pairs(reach: dict[str, list[str]], weights: pd.Series) -> list[tuple[str, float, tuple[str, ...]]]:
    """(demand_id, weight, sites) rows, with a clear error if a weight is missing."""
    missing = [i for i in reach if i not in weights.index]
    _require(not missing, f"no weight for demand points {missing[:5]}")
    return [(i, float(weights[i]), tuple(sorted(reach[i]))) for i in reach]


def mclp(
    weights: pd.Series,
    reach: dict[str, list[str]],
    N: int,
    time_limit: int = config.OPT_TIME_LIMIT,
) -> Solution:
    """Maximal Covering Location Problem: choose N sites, maximise covered weight.

    ``y_i`` stays continuous: with binary ``x_j`` the optimum still puts it at
    0 or 1, and the model solves far faster than with integer ``y``.
    """
    import pulp

    sites = sorted({j for js in reach.values() for j in js})
    _require(N >= 0, f"N must be non-negative, got {N}")
    if N == 0:
        return Solution((), 0.0, 0.0, "Trivial", 0.0)
    _require(
        N <= len(sites),
        f"N={N} exceeds the {len(sites)} sites that reach at least one demand point",
    )

    pairs = _order_pairs(reach, weights)
    start = time.perf_counter()

    problem = pulp.LpProblem("MCLP", pulp.LpMaximize)
    x = pulp.LpVariable.dicts("x", sites, cat="Binary")
    y = pulp.LpVariable.dicts("y", [i for i, _, _ in pairs], lowBound=0, upBound=1)

    problem += pulp.lpSum(weight * y[i] for i, weight, _ in pairs)
    for i, _, site_ids in pairs:
        problem += y[i] <= pulp.lpSum(x[j] for j in site_ids)
    problem += pulp.lpSum(x[j] for j in sites) == N

    problem.solve(pulp.PULP_CBC_CMD(msg=False, timeLimit=time_limit))
    seconds = time.perf_counter() - start

    chosen = tuple(j for j in sites if (x[j].value() or 0) > 0.5)
    _require(
        len(chosen) == N,
        f"solver returned {len(chosen)} sites for N={N} (status {pulp.LpStatus[problem.status]})",
    )
    objective = float(pulp.value(problem.objective) or 0.0)

    status = pulp.LpStatus[problem.status]
    bound = getattr(problem, "bestBound", None)
    if status == "Optimal":
        # CBC proved optimality to its default 1e-4 relative tolerance.
        gap = 0.0
    elif isinstance(bound, (int, float)) and math.isfinite(bound) and objective > 0:
        gap = abs(bound - objective) / abs(objective) * 100
    else:
        gap = None

    return Solution(chosen, objective, seconds, status, gap)


def greedy(
    weights: pd.Series,
    reach: dict[str, list[str]],
    N: int,
) -> Solution:
    """Add the site with the largest marginal gain, N times. The fast fallback.

    Ties go to the lowest ``site_id`` so the result is reproducible.
    """
    sites = sorted({j for js in reach.values() for j in js})
    _require(
        N <= len(sites),
        f"N={N} exceeds the {len(sites)} sites that reach at least one demand point",
    )

    pairs = _order_pairs(reach, weights)
    served_by: dict[str, list[str]] = {}
    for i, _, site_ids in pairs:
        for j in site_ids:
            served_by.setdefault(j, []).append(i)
    weight_of = {i: weight for i, weight, _ in pairs}

    chosen: list[str] = []
    covered: set[str] = set()
    objective = 0.0
    start = time.perf_counter()

    for _ in range(N):
        best_site, best_gain = None, 0.0
        for j in sites:
            if j in chosen:
                continue
            gain = sum(weight_of[i] for i in served_by.get(j, ()) if i not in covered)
            if gain > best_gain + 1e-12:
                best_site, best_gain = j, gain
        if best_site is None:  # everything already covered: take the next unused site
            best_site = next(j for j in sites if j not in chosen)
            best_gain = 0.0
        chosen.append(best_site)
        covered.update(i for i in served_by.get(best_site, ()) if i not in covered)
        objective += best_gain

    return Solution(tuple(chosen), objective, time.perf_counter() - start, "Greedy", None)


def lscp(
    reach: dict[str, list[str]],
    weights: pd.Series | None = None,
    share: float = 1.0,
    time_limit: int = config.OPT_TIME_LIMIT,
) -> Solution:
    """Location Set Covering: the fewest sites reaching every demand point.

    ``share=1.0`` is pure set cover. ``share < 1`` allows a fraction of the
    demand weight to stay uncovered, so a handful of remote clusters cannot
    drive the number of centres.

    The denominator is the weight **reachable at all** within T, not the whole
    region: at T = 15 only 86.3 % of the demand population has a candidate
    within reach, so 99 % of the total would be infeasible. The linking
    constraints ``y_i <= sum x_j`` are kept, otherwise ``y`` would float free
    and the model would "cover" everything at zero cost.
    """
    import pulp

    sites = sorted({j for js in reach.values() for j in js})
    _require(0 < share <= 1.0, f"share must be in (0, 1], got {share}")
    if share < 1.0:
        _require(weights is not None, "a share below 1 needs demand weights")
        pairs = _order_pairs(reach, weights)
        total_weight = sum(weight for _, weight, _ in pairs)
        _require(total_weight > 0, "demand weights sum to zero")
    else:
        pairs = [(i, 0.0, tuple(sorted(js))) for i, js in reach.items()]

    if not sites:
        return Solution((), 0.0, 0.0, "Trivial", 0.0)

    start = time.perf_counter()
    problem = pulp.LpProblem("LSCP", pulp.LpMinimize)
    x = pulp.LpVariable.dicts("x", sites, cat="Binary")
    problem += pulp.lpSum(x[j] for j in sites)

    if share < 1.0:
        y = pulp.LpVariable.dicts("y", [i for i, _, _ in pairs], lowBound=0, upBound=1)
        for i, _, site_ids in pairs:
            problem += y[i] <= pulp.lpSum(x[j] for j in site_ids)
        problem += pulp.lpSum(weight * y[i] for i, weight, _ in pairs) >= share * total_weight
    else:
        for _, _, site_ids in pairs:
            problem += pulp.lpSum(x[j] for j in site_ids) >= 1

    problem.solve(pulp.PULP_CBC_CMD(msg=False, timeLimit=time_limit))
    seconds = time.perf_counter() - start

    chosen = tuple(j for j in sites if (x[j].value() or 0) > 0.5)
    status = pulp.LpStatus[problem.status]
    _require(
        status == "Optimal",
        f"LSCP is {status}: no minimum set (share={share})",
    )

    return Solution(chosen, float(len(chosen)), seconds, status, 0.0)


def lscp_table(
    demand: gpd.GeoDataFrame,
    matrix: pd.DataFrame,
    candidates: gpd.GeoDataFrame,
    thresholds=config.OPT_T[:2],
    weighting: str | None = None,
    weightings=None,
    weights: pd.Series | None = None,
    ivnc: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Cost of full (and 99 %) coverage, per weighting, candidate set and threshold.

    ``weighting=None`` uses the main weighting (vulnerability when the index is
    present). Pass ``weightings`` to get several in one file, which is what the
    report needs: the 99 % site count is 96 in vulnerability weight and 86 in
    population, and the second figure has to be reproducible from the CSV.
    """
    restricted = restrict_candidates(candidates, demand, matrix)
    sets = {
        "restricted": set(restricted["site_id"]),
        "all": set(candidates["site_id"]),
    }
    if weights is None:
        weighting = weighting or main_weighting(ivnc)
        weights = demand_weights(demand, ivnc, how=weighting)
    else:
        weighting = weighting or "custom"

    if weightings is None:
        weightings = (weighting or main_weighting(ivnc),)

    rows = []
    total_pop = float(demand["pop"].sum())
    pop_of_demand = demand.set_index("demand_id")["pop"]
    for current in weightings:
        if weights is not None and len(weightings) == 1:
            w = weights
        else:
            w = demand_weights(demand, ivnc, how=current)
        total_weight = float(w.sum())
        for name, site_ids in sets.items():
            for T in thresholds:
                reach = reach_sets(matrix, T, site_ids=site_ids)
                reachable_ids = sorted(reach)
                reachable = float(w[reachable_ids].sum()) if reach else 0.0
                reachable_pop = (
                    float(pop_of_demand[reachable_ids].sum()) if reach else 0.0
                )
                full = lscp(reach, share=1.0)
                almost = lscp(reach, weights=w, share=0.99)
                rows.append(
                    {
                        "candidates": name,
                        "T": T,
                        "weighting": current,
                        "n_sites_100pct": len(full.sites),
                        "n_sites_99pct": len(almost.sites),
                        # weight share (the objective) and people share side by
                        # side: they differ by ~12 points at T = 15, and the
                        # ceiling table quotes the population one
                        "coverable_pct": 100 * reachable / total_weight,
                        "coverable_pct_pop": 100 * reachable_pop / total_pop,
                        "seconds_100pct": full.seconds,
                        "seconds_99pct": almost.seconds,
                    }
                )
    return pd.DataFrame(rows)


def commune_sites(
    candidates: gpd.GeoDataFrame, demand: gpd.GeoDataFrame
) -> pd.Series:
    """One representative candidate per commune: the one nearest its population centroid.

    The centroid is weighted by demand population, not the geometric centre, so
    a commune whose people all live in one valley does not get a school on the
    far side of its mountain.
    """
    points = demand[["code_commune", "pop", "geometry"]].copy()
    points["x"] = points.geometry.x
    points["y"] = points.geometry.y
    points["xw"] = points["x"] * points["pop"]
    points["yw"] = points["y"] * points["pop"]

    totals = points.groupby("code_commune").agg(
        xw=("xw", "sum"), yw=("yw", "sum"), pop=("pop", "sum")
    )
    centroids = totals.assign(
        x=totals["xw"] / totals["pop"], y=totals["yw"] / totals["pop"]
    ).reset_index()[["code_commune", "x", "y"]]

    sites = candidates[["site_id", "code_commune", "geometry"]].merge(
        centroids, on="code_commune", how="inner"
    )
    sites["distance"] = np.hypot(
        sites.geometry.x - sites["x"], sites.geometry.y - sites["y"]
    )
    nearest = sites.sort_values(
        ["code_commune", "distance", "site_id"], kind="stable"
    ).drop_duplicates("code_commune", keep="first")
    return nearest.set_index("code_commune")["site_id"]


def baseline_sites(
    N: int,
    strategy: str,
    features: gpd.GeoDataFrame,
    site_of_commune: pd.Series,
    reachable_sites,
    rng: np.random.Generator,
) -> list[str]:
    """Site ids chosen by a naive strategy, at the same N as the MCLP."""
    if strategy == "random":
        return list(rng.choice(sorted(reachable_sites), size=N, replace=False))

    known = features[features["code_commune"].isin(site_of_commune.index)]
    ranked = known.sort_values(
        ["pop_2024", "code_commune"], ascending=[False, True], kind="stable"
    )

    if strategy == "capitals":
        capitals = (
            ranked.groupby("province", as_index=False)
            .head(1)
            .sort_values(
                ["pop_2024", "code_commune"], ascending=[False, True], kind="stable"
            )
        )
        order = list(capitals["code_commune"]) + [
            c for c in ranked["code_commune"] if c not in set(capitals["code_commune"])
        ]
    elif strategy == "largest_towns":
        order = list(ranked["code_commune"])
    else:
        raise ValueError(f"unknown baseline strategy {strategy!r}")

    if len(order) < N:
        raise ValueError(
            f"only {len(order)} communes have a candidate site, cannot place N={N}"
        )
    return [site_of_commune[c] for c in order[:N]]


def _incidence(
    reach: dict[str, list[str]], weights: pd.Series
) -> tuple[np.ndarray, np.ndarray, list[str], dict[str, int], list[str]]:
    """Boolean demand x site matrix, used only by the random baseline.

    Bounded by the candidate set in use (231 or 1,229 columns), not by the full
    3,434 x 1,229 product, and needed because 1,000 draws in pure Python sets is
    an order of magnitude slower.
    """
    demand_ids = sorted(reach)
    site_ids = sorted({j for js in reach.values() for j in js})
    column = {site: k for k, site in enumerate(site_ids)}
    matrix = np.zeros((len(demand_ids), len(site_ids)), dtype=bool)
    for row, demand_id in enumerate(demand_ids):
        for site_id in reach[demand_id]:
            matrix[row, column[site_id]] = True
    row_weight = weights.reindex(demand_ids).to_numpy(dtype="float64")
    return matrix, row_weight, site_ids, column, demand_ids


def baselines(
    N: int,
    demand: gpd.GeoDataFrame,
    candidates: gpd.GeoDataFrame,
    features: gpd.GeoDataFrame,
    reach: dict[str, list[str]],
    weights: pd.Series,
    strategies=("capitals", "largest_towns", "random"),
    seed: int = config.OPT_SEED,
    draws: int = config.RANDOM_BASELINE_DRAWS,
    site_of_commune: pd.Series | None = None,
    incidence=None,
) -> pd.DataFrame:
    """Coverage of the naive strategies at the same N, the yardstick for the MCLP.

    ``incidence`` lets the caller reuse the demand x site matrix across N
    values; rebuilding it 30 times per scenario is pure waste.
    """
    if site_of_commune is None:
        site_of_commune = commune_sites(candidates, demand)
    reachable_sites = sorted({j for js in reach.values() for j in js})
    rng = np.random.default_rng(seed)
    total_weight = float(weights.sum())

    rows = []
    for strategy in strategies:
        start = time.perf_counter()
        if strategy == "random":
            matrix, row_weight, site_ids, _, demand_ids = (
                incidence if incidence is not None else _incidence(reach, weights)
            )
            row_pop = (
                demand.set_index("demand_id")["pop"]
                .reindex(demand_ids)
                .to_numpy(dtype="float64")
            )
            total_pop = float(demand["pop"].sum())
            covers, pops_pct, weights_hit, pops_hit = [], [], [], []
            for _ in range(draws):
                picked = rng.choice(len(site_ids), size=N, replace=False)
                covered = matrix[:, picked].any(axis=1)
                weights_hit.append(float(row_weight[covered].sum()))
                pops_hit.append(float(row_pop[covered].sum()))
                covers.append(100 * weights_hit[-1] / total_weight)
                pops_pct.append(100 * pops_hit[-1] / total_pop)
            rows.append(
                {
                    "strategy": strategy,
                    # people and weight are counted separately: with IVNC weights
                    # their ratio is not a population, and mixing them duplicates
                    # covered_vulnerable_pop
                    "covered_pop": float(np.mean(pops_hit)),
                    "covered_weight": float(np.mean(weights_hit)),
                    "coverage_pct": float(np.mean(covers)),
                    "coverage_pct_pop": float(np.mean(pops_pct)),
                    "coverage_pct_std": float(np.std(covers)),
                    "draws": draws,
                    "seconds": time.perf_counter() - start,
                    "site_ids": None,
                }
            )
        else:
            sites = baseline_sites(
                N, strategy, features, site_of_commune, reachable_sites, rng
            )
            stats = coverage_of(sites, reach, demand, weights)
            rows.append(
                {
                    "strategy": strategy,
                    "covered_pop": stats["covered_pop"],
                    "covered_weight": stats["covered_weight"],
                    "coverage_pct": stats["coverage_pct"],
                    "coverage_pct_pop": stats["coverage_pct_pop"],
                    "coverage_pct_std": 0.0,
                    "draws": 1,
                    "seconds": time.perf_counter() - start,
                    "site_ids": list(sites),
                }
            )

    table = pd.DataFrame(rows)
    table["N"] = N
    return table[
        [
            "N",
            "strategy",
            "covered_pop",
            "covered_weight",
            "coverage_pct",
            "coverage_pct_pop",
            "coverage_pct_std",
            "draws",
            "seconds",
            "site_ids",
        ]
    ]


_WORKER: dict = {}


def _init_solver(reach: dict[str, list[str]], weights: pd.Series) -> None:
    """Give each worker its reach table once, instead of per task."""
    _WORKER["reach"] = reach
    _WORKER["weights"] = weights


def _solve_one(N: int) -> tuple[int, Solution]:
    return N, mclp(_WORKER["weights"], _WORKER["reach"], N)


def scenario_grid(
    inputs: Inputs,
    weightings=None,
    thresholds=config.OPT_T,
    n_max: int = config.OPT_N_MAX,
    candidate_sets=("restricted", "all"),
    workers: int | None = None,
) -> pd.DataFrame:
    """Every MCLP and baseline run the outputs and the simulator need.

    One row per scenario x N x strategy: 2 candidate sets x 4 thresholds x the
    weightings x 30 N x 4 strategies. Precomputed once, so the dashboard never
    calls a solver.

    The 240 MCLP solves are the cost: `all` at T = 60 is 1,229 binary sites
    against 3,416 demand constraints and takes seconds each, so N is solved in
    parallel across cores. Set ``workers=1`` for a deterministic serial run.
    """
    if weightings is None:
        # main weighting first: the first rows of the parquet are then the
        # recommendation, and the variant follows as sensitivity
        main = main_weighting(inputs.ivnc)
        weightings = (main,) + tuple(
            w for w in available_weightings(inputs.ivnc) if w != main
        )
    if workers is None:
        workers = min(8, os.cpu_count() or 1)

    restricted = restrict_candidates(inputs.candidates, inputs.demand, inputs.matrix)
    sets = {
        "restricted": (restricted, set(restricted["site_id"])),
        "all": (inputs.candidates, set(inputs.candidates["site_id"])),
    }

    rows = []
    for name in candidate_sets:
        candidate_frame, site_ids = sets[name]
        site_of_commune = commune_sites(candidate_frame, inputs.demand)
        for T in thresholds:
            reach = reach_sets(inputs.matrix, T, site_ids=site_ids)
            for weighting in weightings:
                weights = demand_weights(inputs.demand, inputs.ivnc, how=weighting)
                scenario = f"{name}_T{T}_{weighting}"

                Ns = range(1, n_max + 1)
                if workers > 1:
                    with ProcessPoolExecutor(
                        max_workers=workers,
                        initializer=_init_solver,
                        initargs=(reach, weights),
                    ) as pool:
                        solutions = dict(pool.map(_solve_one, Ns))
                else:
                    solutions = {N: mclp(weights, reach, N) for N in Ns}

                incidence = _incidence(reach, weights)
                for N in Ns:
                    solution = solutions[N]
                    stats = coverage_of(
                        solution.sites, reach, inputs.demand, weights
                    )
                    rows.append(
                        {
                            "scenario": scenario,
                            "candidates": name,
                            "T": T,
                            "weighting": weighting,
                            "N": N,
                            "strategy": "mclp",
                            "covered_pop": stats["covered_pop"],
                            "covered_vulnerable_pop": stats["covered_weight"],
                            "coverage_pct": stats["coverage_pct"],
                            "coverage_pct_pop": stats["coverage_pct_pop"],
                            "coverage_pct_std": 0.0,
                            "site_ids": list(solution.sites),
                            "solve_seconds": solution.seconds,
                            "gap": solution.gap,
                        }
                    )
                    naive = baselines(
                        N,
                        inputs.demand,
                        candidate_frame,
                        inputs.features,
                        reach,
                        weights,
                        site_of_commune=site_of_commune,
                        incidence=incidence,
                    )
                    for _, row in naive.iterrows():
                        rows.append(
                            {
                                "scenario": scenario,
                                "candidates": name,
                                "T": T,
                                "weighting": weighting,
                                "N": N,
                                "strategy": row["strategy"],
                                "covered_pop": row["covered_pop"],
                                "covered_vulnerable_pop": row["covered_weight"],
                                "coverage_pct": row["coverage_pct"],
                                "coverage_pct_pop": row["coverage_pct_pop"],
                                "coverage_pct_std": row["coverage_pct_std"],
                                "site_ids": row["site_ids"],
                                "solve_seconds": row["seconds"],
                                # a naive rule is not a MIP: no optimality to prove
                                "gap": float("nan"),
                            }
                        )

    table = pd.DataFrame(rows)
    pivot = table.pivot_table(
        index=["scenario", "N"], columns="strategy", values="coverage_pct"
    )
    beaten = pivot[pivot["mclp"] < pivot[["capitals", "largest_towns", "random"]].max(axis=1)]
    _require(
        beaten.empty,
        f"the MCLP is beaten by a naive strategy in {len(beaten)} scenario rows: "
        f"{beaten.head(3).to_dict('index')}",
    )
    return table


def no_regret_shares(grid: pd.DataFrame) -> pd.DataFrame:
    """For each N, the share of MCLP scenarios that picked each site.

    A site with a share of 0.5 or more is "no-regret" at that N: it survives
    every threshold, candidate set and weighting we tried.
    """
    exact = grid[grid["strategy"] == "mclp"]
    scenarios_per_n = exact.groupby("N")["scenario"].nunique()

    picked = (
        exact[["N", "site_ids"]]
        .explode("site_ids")
        .dropna(subset=["site_ids"])
        .rename(columns={"site_ids": "site_id"})
        .groupby(["N", "site_id"])
        .size()
        .rename("picks")
        .reset_index()
    )
    picked["no_regret_share"] = picked["picks"] / picked["N"].map(scenarios_per_n)
    return picked[["N", "site_id", "no_regret_share"]]


def centres_selected(
    grid: pd.DataFrame,
    candidates: gpd.GeoDataFrame,
    features: gpd.GeoDataFrame,
) -> pd.DataFrame:
    """One row per chosen site per MCLP scenario, with the name fallback and no-regret share.

    Nineteen candidate sites have no OSM name; the contract requires a
    non-empty ``name``, so they fall back to "<class> - <commune>".
    """
    exact = grid[grid["strategy"] == "mclp"][
        ["scenario", "N", "site_ids", "covered_pop", "covered_vulnerable_pop"]
    ]
    rows = (
        exact.explode("site_ids")
        .dropna(subset=["site_ids"])
        .rename(columns={"site_ids": "site_id"})
    )

    meta = candidates[["site_id", "code_commune", "class", "name"]].copy()
    meta["x"] = candidates.geometry.centroid.x.round(1)
    meta["y"] = candidates.geometry.centroid.y.round(1)

    rows = rows.merge(meta, on="site_id", how="left").merge(
        features[["code_commune", "name_fr"]], on="code_commune", how="left"
    )
    rows["name"] = rows["name"].fillna(rows["class"] + " - " + rows["name_fr"])
    rows = rows.merge(no_regret_shares(grid), on=["N", "site_id"], how="left")

    return rows[
        [
            "site_id",
            "code_commune",
            "class",
            "name",
            "x",
            "y",
            "scenario",
            "N",
            "covered_pop",
            "covered_vulnerable_pop",
            "no_regret_share",
        ]
    ].sort_values(["scenario", "N", "site_id"], kind="stable")


def write_outputs(
    grid: pd.DataFrame,
    lscp: pd.DataFrame,
    inputs: Inputs,
    processed=None,
) -> dict[str, Path]:
    """Write the three optimisation artefacts the dashboard and the report read."""
    directory = Path(processed) if processed is not None else config.PROCESSED
    directory.mkdir(parents=True, exist_ok=True)

    results_path = directory / config.OPT_RESULTS.name
    centres_path = directory / config.CENTRES_SELECTED.name
    lscp_path = directory / config.LSCP_RESULTS.name

    results = grid.copy()
    results["gap"] = pd.to_numeric(results["gap"], errors="coerce")
    results.to_parquet(results_path, index=False)

    centres = centres_selected(grid, inputs.candidates, inputs.features)
    centres.to_csv(centres_path, index=False, encoding="utf-8")

    lscp.to_csv(lscp_path, index=False, encoding="utf-8")

    return {"results": results_path, "centres": centres_path, "lscp": lscp_path}


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(
        description="FractureNum optimisation: MCLP, LSCP and naive baselines."
    )
    parser.add_argument(
        "--quick",
        action="store_true",
        help="development run: restricted candidates, T=15, N<=10",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="solver processes (default: min(8, cores)); lower it to keep a laptop usable",
    )
    args = parser.parse_args(argv)

    inputs = load()
    summary = check_inputs(inputs)
    share = 100 * summary["demand_pop"] / config.POP_TOTAL_TTA

    restricted = restrict_candidates(inputs.candidates, inputs.demand, inputs.matrix)
    n_school = int((restricted["class"] == "school_any").sum())
    main_w = main_weighting(inputs.ivnc)
    weights = demand_weights(inputs.demand, inputs.ivnc, how=main_w)

    all_ceiling = ceiling_table(
        inputs.demand, inputs.matrix, thresholds=(config.OPT_T_MAIN,)
    )
    restricted_ceiling = ceiling_table(
        inputs.demand,
        inputs.matrix,
        site_ids=set(restricted["site_id"]),
        thresholds=(config.OPT_T_MAIN,),
    )

    print("optimize: inputs ok")
    print(
        f"  demand      {summary['demand_points']:,} points / "
        f"{summary['demand_pop']:,.0f} people ({share:.1f}% of {config.POP_TOTAL_TTA:,})"
    )
    print(
        f"  candidates  {summary['candidates']:,} sites, "
        f"{len(EXPECTED_CLASSES)} classes, {summary['unnamed_candidates']} unnamed"
    )
    print(
        f"  restricted  {len(restricted):,} sites "
        f"({len(restricted) - n_school:,} host + {n_school:,} schools, one per commune)"
    )
    print(
        f"  matrix      {summary['matrix_pairs']:,} pairs "
        f"within {config.TT_LIMIT_MIN} min"
    )
    print(
        f"  ceiling     T={config.OPT_T_MAIN}: "
        f"{all_ceiling['coverage_pct'].iloc[0]:.1f}% all sites, "
        f"{restricted_ceiling['coverage_pct'].iloc[0]:.1f}% restricted"
    )
    variant = ", ".join(
        w for w in available_weightings(inputs.ivnc) if w != main_w
    ) or "none"
    print(f"  weights     {main_w} (main); variant: {variant}")

    thresholds = (config.OPT_T_MAIN,) if args.quick else config.OPT_T
    n_max = 10 if args.quick else config.OPT_N_MAX
    candidate_sets = ("restricted",) if args.quick else ("restricted", "all")

    start = time.perf_counter()
    grid = scenario_grid(
        inputs, thresholds=thresholds, n_max=n_max, candidate_sets=candidate_sets,
        workers=args.workers,
    )
    grid_seconds = time.perf_counter() - start

    scenario = f"restricted_T{config.OPT_T_MAIN}_{main_w}"
    at_ten = grid[
        (grid["scenario"] == scenario) & (grid["N"] == 10)
    ].set_index("strategy")
    naive = at_ten.drop(index="mclp")
    exact = at_ten.loc["mclp"]
    best_weight = float(naive["coverage_pct"].max())
    best_people = float(naive["coverage_pct_pop"].max())

    print(f"  grid        {len(grid):,} rows in {grid_seconds:.1f}s")
    print(
        f"  N=10        {main_w}: {exact['coverage_pct']:.1f}% of weight, "
        f"{exact['coverage_pct_pop']:.1f}% of people ({exact['covered_pop']:,.0f}); "
        f"best naive {best_weight:.1f}% / {best_people:.1f}%"
    )

    lscp_weightings = (main_w,) + tuple(
        w for w in available_weightings(inputs.ivnc) if w != main_w
    )
    starts = lscp_table(
        inputs.demand,
        inputs.matrix,
        inputs.candidates,
        thresholds=(config.OPT_T_MAIN,) if args.quick else config.OPT_T[:2],
        weightings=lscp_weightings,
        ivnc=inputs.ivnc,
    )
    first = starts.iloc[0]
    others = starts[
        (starts["candidates"] == "restricted") & (starts["T"] == config.OPT_T_MAIN)
    ].set_index("weighting")
    population_note = ""
    if "population" in others.index:
        population_note = (
            f"; {others.loc['population', 'n_sites_99pct']:.0f} en poids population"
        )
    print(
        f"  lscp        T={config.OPT_T_MAIN} restricted: "
        f"{first['n_sites_100pct']:.0f} sites for 100%, "
        f"{first['n_sites_99pct']:.0f} for 99% of the "
        f"{first['coverable_pct']:.1f}% of weight reachable{population_note}"
    )

    if args.quick:
        print("  outputs     skipped: --quick is a development run, artefacts untouched")
    else:
        paths = write_outputs(grid, starts, inputs)
        centres = pd.read_csv(
            paths["centres"], dtype={"code_commune": str, "site_id": str}
        )
        print(
            f"  outputs     {paths['results'].name} ({len(grid):,} rows), "
            f"{paths['centres'].name} ({len(centres):,}), "
            f"{paths['lscp'].name} ({len(starts)})"
        )

        no_regret = centres[centres["no_regret_share"] >= config.OPT_NO_REGRET_SHARE]
        for N in (10, 20):
            if N in set(centres["N"]):
                print(
                    f"  no-regret   N={N}: "
                    f"{no_regret[no_regret['N'] == N]['site_id'].nunique()} sites "
                    f"in >= {config.OPT_NO_REGRET_SHARE:.0%} of scenarios"
                )

    print(
        f"  warnings    {summary['communes_without_candidate']} communes have no candidate site, "
        f"{summary['unreachable_demand']} demand points reach no site"
    )


if __name__ == "__main__":
    main()
