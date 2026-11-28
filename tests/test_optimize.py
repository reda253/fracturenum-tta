"""Tests for the optimisation stage."""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from src import config, optimize


@pytest.fixture(scope="module")
def inputs():
    return optimize.load()


def test_inputs_match_the_frozen_expectations(inputs):
    summary = optimize.check_inputs(inputs)

    assert summary["communes"] == config.N_COMMUNES
    assert summary["demand_points"] == optimize.EXPECTED_DEMAND_POINTS
    assert summary["demand_pop"] == pytest.approx(optimize.EXPECTED_DEMAND_POP, abs=0.5)
    assert summary["candidates"] == optimize.EXPECTED_CANDIDATES
    assert summary["matrix_pairs"] == optimize.EXPECTED_MATRIX_PAIRS
    assert summary["unreachable_demand"] == optimize.EXPECTED_UNREACHABLE_DEMAND
    assert (
        summary["communes_without_candidate"]
        == optimize.EXPECTED_COMMUNES_WITHOUT_CANDIDATE
    )


def test_commune_codes_are_text(inputs):
    # Tanger is 1511010: seven digits would lose the leading position as an int
    assert inputs.features["code_commune"].map(type).eq(str).all()
    assert inputs.demand["code_commune"].map(type).eq(str).all()
    assert inputs.candidates["code_commune"].map(type).eq(str).all()


def test_duplicate_site_is_rejected(inputs):
    # replace, not append: keep the row count so the uniqueness check is isolated
    duplicated = inputs.candidates.copy()
    duplicated.loc[duplicated.index[1], "site_id"] = duplicated.loc[
        duplicated.index[0], "site_id"
    ]
    bad = dataclasses.replace(inputs, candidates=duplicated)
    with pytest.raises(ValueError, match="site_id"):
        optimize.check_inputs(bad)


def test_population_drift_is_rejected(inputs):
    demand = inputs.demand.copy()
    demand.loc[demand.index[0], "pop"] += 1.0
    bad = dataclasses.replace(inputs, demand=demand)
    with pytest.raises(ValueError, match="population"):
        optimize.check_inputs(bad)


def test_pair_beyond_the_time_limit_is_rejected(inputs):
    matrix = inputs.matrix.copy()
    matrix.loc[matrix.index[0], "minutes"] = config.TT_LIMIT_MIN + 1
    bad = dataclasses.replace(inputs, matrix=matrix)
    with pytest.raises(ValueError, match="limit"):
        optimize.check_inputs(bad)


def test_unknown_commune_is_rejected(inputs):
    candidates = inputs.candidates.copy()
    candidates.loc[candidates.index[0], "code_commune"] = "9999999"
    bad = dataclasses.replace(inputs, candidates=candidates)
    with pytest.raises(ValueError, match="unknown communes"):
        optimize.check_inputs(bad)


# --- candidate restriction -------------------------------------------------

def test_restricted_set_has_the_expected_composition(inputs):
    restricted = optimize.restrict_candidates(inputs.candidates, inputs.demand, inputs.matrix)

    assert len(restricted) == optimize.EXPECTED_RESTRICTED_SITES
    assert (restricted["class"] != "school_any").sum() == (
        optimize.EXPECTED_RESTRICTED_NON_SCHOOL
    )
    assert (restricted["class"] == "school_any").sum() == (
        optimize.EXPECTED_RESTRICTED_SCHOOLS
    )
    assert restricted["site_id"].is_unique
    assert restricted.crs.to_string() == config.CRS_METRIC


def test_restricted_set_keeps_one_school_per_commune(inputs):
    restricted = optimize.restrict_candidates(
        inputs.candidates, inputs.demand, inputs.matrix
    )
    schools = restricted[restricted["class"] == "school_any"]

    assert schools["code_commune"].is_unique

    # the rule: the school reaching the most people within 15 min, ties to lowest id
    pairs = inputs.matrix.loc[
        inputs.matrix["minutes"] <= config.OPT_T_MAIN, ["demand_id", "site_id"]
    ].merge(inputs.demand[["demand_id", "pop"]], on="demand_id", how="left")
    reachable = pairs.groupby("site_id")["pop"].sum()

    candidates = inputs.candidates[inputs.candidates["class"] == "school_any"].copy()
    candidates["reachable_pop"] = candidates["site_id"].map(reachable).fillna(0.0)
    expected = (
        candidates.sort_values(
            ["code_commune", "reachable_pop", "site_id"],
            ascending=[True, False, True],
            kind="stable",
        )
        .drop_duplicates("code_commune")
        .set_index("code_commune")["site_id"]
    )

    assert schools.set_index("code_commune")["site_id"].equals(
        expected.loc[schools["code_commune"]]
    )


def test_the_school_rule_prefers_reach_over_osm_order(inputs):
    restricted = optimize.restrict_candidates(
        inputs.candidates, inputs.demand, inputs.matrix
    )
    chosen = set(restricted.loc[restricted["class"] == "school_any", "site_id"])

    lowest_id = (
        inputs.candidates[inputs.candidates["class"] == "school_any"]
        .sort_values("site_id", kind="stable")
        .drop_duplicates("code_commune")["site_id"]
    )
    assert len(set(lowest_id) - chosen) > 0, "the rule is supposed to change schools"


def test_restricted_set_is_deterministic(inputs):
    first = optimize.restrict_candidates(inputs.candidates, inputs.demand, inputs.matrix)
    shuffled = inputs.candidates.sample(frac=1.0, random_state=7).reset_index(drop=True)
    second = optimize.restrict_candidates(shuffled, inputs.demand, inputs.matrix)

    assert list(first["site_id"]) == list(second["site_id"])


# --- demand weights --------------------------------------------------------

def test_population_weights_reproduce_the_demand_total(inputs):
    weights = optimize.demand_weights(inputs.demand, how="population")

    assert weights.index.equals(
        pd.Index(inputs.demand["demand_id"], name="demand_id")
    )
    assert weights.sum() == pytest.approx(optimize.EXPECTED_DEMAND_POP, abs=0.5)
    assert (weights > 0).all()


def test_ivnc_weights_require_the_index(inputs):
    with pytest.raises(ValueError, match="ivnc_results.csv"):
        optimize.demand_weights(inputs.demand, ivnc=None, how="ivnc")


def test_ivnc_weights_scale_the_population(inputs):
    index = pd.DataFrame(
        {
            "code_commune": inputs.features["code_commune"],
            "ivnc": 50.0,
        }
    )
    weights = optimize.demand_weights(inputs.demand, ivnc=index, how="ivnc")

    assert weights.sum() == pytest.approx(optimize.EXPECTED_DEMAND_POP * 0.5, abs=0.5)


def test_ivnc_weights_reject_an_incomplete_index(inputs):
    index = pd.DataFrame(
        {
            "code_commune": inputs.features["code_commune"].iloc[1:],
            "ivnc": 50.0,
        }
    )
    with pytest.raises(ValueError, match="no score for communes"):
        optimize.demand_weights(inputs.demand, ivnc=index, how="ivnc")


def test_only_population_is_available_without_the_index(inputs):
    assert optimize.available_weightings(None) == ("population",)
    assert optimize.available_weightings(pd.DataFrame()) == ("population", "ivnc")


def test_the_main_weighting_is_vulnerability(inputs):
    assert optimize.main_weighting(inputs.ivnc) == "ivnc"


def test_the_main_weighting_falls_back_to_population():
    assert optimize.main_weighting(None) == "population"


def test_the_grid_lists_the_main_weighting_first(inputs):
    grid = optimize.scenario_grid(
        inputs,
        thresholds=(15,),
        n_max=1,
        candidate_sets=("restricted",),
        workers=1,
    )
    order = list(dict.fromkeys(grid["scenario"]))
    assert order == ["restricted_T15_ivnc", "restricted_T15_population"]


def test_lscp_table_can_report_both_weightings(inputs):
    table = optimize.lscp_table(
        inputs.demand, inputs.matrix, inputs.candidates, thresholds=(15,),
        weightings=("ivnc", "population"), ivnc=inputs.ivnc,
    )
    assert set(table["weighting"]) == {"ivnc", "population"}

    t15 = table[(table["candidates"] == "restricted") & (table["T"] == 15)].set_index(
        "weighting"
    )
    # the report quotes both: 96 in vulnerability weight, 86 in population
    assert t15.loc["ivnc", "n_sites_99pct"] == 96
    assert t15.loc["population", "n_sites_99pct"] == 86
    # full coverage does not depend on the weight: the constraint is the same
    assert t15.loc["ivnc", "n_sites_100pct"] == 139
    assert t15.loc["population", "n_sites_100pct"] == 139


def test_lscp_defaults_to_the_main_weighting(inputs):
    table = optimize.lscp_table(
        inputs.demand,
        inputs.matrix,
        inputs.candidates,
        thresholds=(15,),
        ivnc=inputs.ivnc,
    )
    assert set(table["weighting"]) == {"ivnc"}


# --- reach sets and the coverage ceiling -----------------------------------

def test_ceiling_matches_the_accessibility_layer(inputs):
    table = optimize.ceiling_table(
        inputs.demand, inputs.matrix, thresholds=tuple(optimize.CEILING_ALL_SITES)
    ).set_index("T")

    for T, expected in optimize.CEILING_ALL_SITES.items():
        assert table.loc[T, "coverage_pct"] == pytest.approx(expected, abs=0.05), T


def test_restricted_ceiling_matches_the_accessibility_layer(inputs):
    restricted = optimize.restrict_candidates(inputs.candidates, inputs.demand, inputs.matrix)
    table = optimize.ceiling_table(
        inputs.demand,
        inputs.matrix,
        site_ids=set(restricted["site_id"]),
        thresholds=tuple(optimize.CEILING_RESTRICTED),
    ).set_index("T")

    for T, expected in optimize.CEILING_RESTRICTED.items():
        assert table.loc[T, "coverage_pct"] == pytest.approx(expected, abs=0.05), T


def test_reach_sets_respect_the_threshold(inputs):
    T = 15
    reach = optimize.reach_sets(inputs.matrix, T)
    pairs = inputs.matrix[inputs.matrix["minutes"] <= T]
    allowed = set(zip(pairs["demand_id"], pairs["site_id"]))

    for demand_id, sites in reach.items():
        assert sites == sorted(set(sites))
        for site_id in sites:
            assert (demand_id, site_id) in allowed


def test_reach_sets_leave_out_the_unreachable(inputs):
    unreachable = set(inputs.demand["demand_id"]) - set(inputs.matrix["demand_id"])
    reach = optimize.reach_sets(inputs.matrix, config.OPT_T_MAIN)

    assert len(unreachable) == optimize.EXPECTED_UNREACHABLE_DEMAND
    assert not (unreachable & set(reach))


def test_walk_variant_cannot_reach_more(inputs):
    walk = inputs.demand.set_index("demand_id")["walk_min"]
    car = optimize.reach_sets(inputs.matrix, 15)
    car_walk = optimize.reach_sets(inputs.matrix, 15, walk=walk)

    assert set(car_walk) <= set(car)
    for demand_id, sites in car_walk.items():
        assert set(sites) <= set(car[demand_id])

    assert (
        optimize.coverage_stats(inputs.demand, car_walk)["coverage_pct"]
        <= optimize.coverage_stats(inputs.demand, car)["coverage_pct"]
    )


def test_reach_sets_on_a_toy_matrix():
    matrix = pd.DataFrame(
        {
            "demand_id": ["D1", "D1", "D2"],
            "site_id": ["S1", "S2", "S2"],
            "minutes": [5.0, 20.0, 10.0],
        }
    )
    demand = pd.DataFrame({"demand_id": ["D1", "D2"], "pop": [100.0, 50.0]})
    weights = pd.Series([100.0, 50.0], index=["D1", "D2"])

    assert optimize.reach_sets(matrix, 15) == {"D1": ["S1"], "D2": ["S2"]}

    walk = pd.Series({"D1": 11.0, "D2": 0.0})  # D1: 5 + 11 = 16 > 15
    assert optimize.reach_sets(matrix, 15, walk=walk) == {"D2": ["S2"]}

    stats = optimize.coverage_stats(demand, {"D1": ["S1"], "D2": ["S2"]}, weights)
    assert stats["covered_pop"] == 150.0
    assert stats["coverage_pct"] == pytest.approx(100.0)
    assert stats["covered_weight"] == 150.0


def test_coverage_stats_ignore_uncovered_demand():
    demand = pd.DataFrame({"demand_id": ["D1", "D2"], "pop": [100.0, 50.0]})
    stats = optimize.coverage_stats(demand, {"D1": ["S1"]})

    assert stats["covered_pop"] == 100.0
    assert stats["coverage_pct"] == pytest.approx(100 * 100 / 150)
    assert stats["coverage_pct_pop"] == pytest.approx(100 * 100 / 150)
    assert stats["covered_points"] == 1


def test_the_two_denominators_differ_under_ivnc_weights():
    demand = pd.DataFrame({"demand_id": ["D1", "D2"], "pop": [100.0, 50.0]})
    weights = pd.Series({"D1": 80.0, "D2": 50.0})  # vulnerable demand is D1

    stats = optimize.coverage_stats(demand, {"D1": ["S1"]}, weights)

    assert stats["coverage_pct_pop"] == pytest.approx(100 * 100 / 150)
    assert stats["coverage_pct"] == pytest.approx(100 * 80 / 130)
    assert stats["coverage_pct"] != pytest.approx(stats["coverage_pct_pop"])


# --- MCLP and greedy -------------------------------------------------------

TOY_REACH = {
    "D1": ["S1"],
    "D2": ["S1", "S2"],
    "D3": ["S2"],
    "D4": ["S3"],
}
TOY_WEIGHTS = pd.Series({"D1": 100.0, "D2": 80.0, "D3": 60.0, "D4": 40.0})


def test_mclp_picks_the_largest_covered_weight_on_a_toy_problem():
    # S1 covers 180, S2 covers 140, S3 covers 40
    solution = optimize.mclp(TOY_WEIGHTS, TOY_REACH, 1)

    assert solution.sites == ("S1",)
    assert solution.objective == pytest.approx(180.0)
    assert solution.status == "Optimal"


def test_mclp_with_n_equal_to_every_site_covers_everything():
    solution = optimize.mclp(TOY_WEIGHTS, TOY_REACH, 3)

    assert len(solution.sites) == 3
    assert solution.objective == pytest.approx(280.0)


def test_greedy_agrees_with_mclp_on_the_toy_problem():
    greedy = optimize.greedy(TOY_WEIGHTS, TOY_REACH, 1)

    assert greedy.sites == ("S1",)
    assert greedy.objective == pytest.approx(180.0)


def test_mclp_rejects_more_sites_than_exist():
    with pytest.raises(ValueError, match="exceeds the 3 sites"):
        optimize.mclp(TOY_WEIGHTS, TOY_REACH, 4)


def test_mclp_with_zero_sites_covers_nothing():
    solution = optimize.mclp(TOY_WEIGHTS, TOY_REACH, 0)

    assert solution.sites == ()
    assert solution.objective == 0.0


@pytest.fixture(scope="module")
def restricted_problem(inputs):
    restricted = optimize.restrict_candidates(inputs.candidates, inputs.demand, inputs.matrix)
    reach = optimize.reach_sets(
        inputs.matrix, config.OPT_T_MAIN, site_ids=set(restricted["site_id"])
    )
    weights = optimize.demand_weights(inputs.demand, how="population")
    return reach, weights


def test_mclp_matches_the_plan_benchmark(restricted_problem, inputs):
    reach, weights = restricted_problem
    ten = optimize.mclp(weights, reach, 10)
    thirty = optimize.mclp(weights, reach, 30)

    assert len(ten.sites) == 10
    assert len(thirty.sites) == 30
    # re-measured with the reach-based school rule (25 Nov); the older
    # lowest-site_id set gave 72.0 / 79.9 on the same model
    assert optimize.coverage_of(ten.sites, reach, inputs.demand, weights)[
        "coverage_pct_pop"
    ] == pytest.approx(72.4, abs=0.3)
    assert optimize.coverage_of(thirty.sites, reach, inputs.demand, weights)[
        "coverage_pct_pop"
    ] == pytest.approx(80.3, abs=0.3)


def test_coverage_never_decreases_with_n(restricted_problem, inputs):
    reach, weights = restricted_problem
    previous = 0.0
    for N in (1, 5, 10, 20):
        solution = optimize.mclp(weights, reach, N)
        covered = optimize.coverage_of(solution.sites, reach, inputs.demand, weights)[
            "covered_pop"
        ]
        assert covered >= previous - 1e-6, N
        previous = covered


def test_greedy_is_within_one_percent_of_the_milp(restricted_problem):
    reach, weights = restricted_problem
    exact = optimize.mclp(weights, reach, 10)
    fast = optimize.greedy(weights, reach, 10)

    assert len(fast.sites) == 10
    assert fast.objective <= exact.objective + 1e-6
    assert fast.objective >= exact.objective * 0.99


# --- LSCP ------------------------------------------------------------------

def test_lscp_finds_the_minimum_set_cover_on_a_toy_problem():
    solution = optimize.lscp(TOY_REACH, share=1.0)

    assert len(solution.sites) == 3
    assert set(solution.sites) == {"S1", "S2", "S3"}
    assert solution.status == "Optimal"


def test_lscp_allows_a_tiny_point_to_stay_uncovered_at_99_pct():
    reach = {"D1": ["S1"], "D2": ["S1", "S2"], "D3": ["S2"], "D4": ["S3"]}
    weights = pd.Series({"D1": 100.0, "D2": 80.0, "D3": 60.0, "D4": 1.0})

    full = optimize.lscp(reach, share=1.0)
    loose = optimize.lscp(reach, weights=weights, share=0.99)

    assert len(full.sites) == 3
    # 240 of 241 is 99.6 %, so the 1-person cluster does not justify a site
    assert set(loose.sites) == {"S1", "S2"}


def test_lscp_requires_weights_for_a_partial_share():
    with pytest.raises(ValueError, match="needs demand weights"):
        optimize.lscp(TOY_REACH, share=0.99)


def test_lscp_covers_every_reachable_demand_point(restricted_problem, inputs):
    reach, weights = restricted_problem
    solution = optimize.lscp(reach, share=1.0)

    covered = optimize.restrict_reach(solution.sites, reach)
    assert len(covered) == len(reach)
    assert len(solution.sites) == int(solution.objective)


def test_lscp_99_covers_99_pct_of_the_reachable_weight(restricted_problem, inputs):
    reach, weights = restricted_problem
    solution = optimize.lscp(reach, weights=weights, share=0.99)

    reachable = float(weights[sorted(reach)].sum())
    covered = optimize.restrict_reach(solution.sites, reach)
    covered_weight = float(weights[sorted(covered)].sum())

    assert covered_weight >= 0.99 * reachable - 1e-6
    assert len(solution.sites) <= len(optimize.lscp(reach, share=1.0).sites)


def test_lscp_table_reports_both_shares(inputs):
    table = optimize.lscp_table(
        inputs.demand, inputs.matrix, inputs.candidates, thresholds=(15,),
        ivnc=inputs.ivnc,
    )

    assert set(table["candidates"]) == {"restricted", "all"}
    assert (table["n_sites_99pct"] <= table["n_sites_100pct"]).all()
    assert table["coverable_pct"].between(0, 100).all()
    assert table["coverable_pct_pop"].between(0, 100).all()
    # the vulnerable are less reachable than people in general
    assert (table["coverable_pct_pop"] > table["coverable_pct"]).all()


# --- naive baselines -------------------------------------------------------

@pytest.fixture(scope="module")
def baseline_table(inputs, restricted_problem):
    reach, weights = restricted_problem
    restricted = optimize.restrict_candidates(inputs.candidates, inputs.demand, inputs.matrix)
    return optimize.baselines(
        10, inputs.demand, restricted, inputs.features, reach, weights
    )


def test_baselines_return_the_three_strategies(baseline_table):
    assert set(baseline_table["strategy"]) == {"capitals", "largest_towns", "random"}
    assert (baseline_table["N"] == 10).all()
    assert baseline_table["coverage_pct"].between(0, 100).all()
    # 1,000 draws make the random line a mean with a spread
    assert baseline_table.set_index("strategy").loc["random", "draws"] == 1000


def test_mclp_beats_every_baseline_at_the_same_n(baseline_table, restricted_problem, inputs):
    reach, weights = restricted_problem
    exact = optimize.mclp(weights, reach, 10)
    covered = optimize.coverage_of(exact.sites, reach, inputs.demand, weights)

    assert covered["coverage_pct"] > baseline_table["coverage_pct"].max()


def test_random_baseline_is_reproducible(restricted_problem, inputs):
    reach, weights = restricted_problem
    restricted = optimize.restrict_candidates(inputs.candidates, inputs.demand, inputs.matrix)

    first = optimize.baselines(
        5, inputs.demand, restricted, inputs.features, reach, weights,
        strategies=("random",),
    )["coverage_pct"].iloc[0]
    second = optimize.baselines(
        5, inputs.demand, restricted, inputs.features, reach, weights,
        strategies=("random",),
    )["coverage_pct"].iloc[0]

    assert first == pytest.approx(second)


def test_commune_sites_returns_one_site_per_commune(inputs):
    site_of = optimize.commune_sites(inputs.candidates, inputs.demand)

    assert len(site_of) == 135
    assert site_of.is_unique
    assert set(site_of.values) <= set(inputs.candidates["site_id"])


def test_largest_towns_uses_the_most_populated_communes(inputs):
    site_of = optimize.commune_sites(inputs.candidates, inputs.demand)
    reach = optimize.reach_sets(inputs.matrix, config.OPT_T_MAIN)
    reachable = sorted({j for js in reach.values() for j in js})
    rng = np.random.default_rng(config.OPT_SEED)

    sites = optimize.baseline_sites(
        N=10,
        strategy="largest_towns",
        features=inputs.features,
        site_of_commune=site_of,
        reachable_sites=reachable,
        rng=rng,
    )

    chosen = [site_of[site_of == s].index[0] for s in sites]
    ranked = (
        inputs.features[inputs.features["code_commune"].isin(site_of.index)]
        .sort_values(["pop_2024", "code_commune"], ascending=[False, True])
        ["code_commune"]
        .head(10)
        .tolist()
    )
    assert chosen == ranked


def test_capitals_start_with_every_province(inputs):
    site_of = optimize.commune_sites(inputs.candidates, inputs.demand)
    rng = np.random.default_rng(config.OPT_SEED)

    sites = optimize.baseline_sites(
        N=8, strategy="capitals", features=inputs.features,
        site_of_commune=site_of, reachable_sites=sorted(site_of.values), rng=rng,
    )

    communes = {site_of[site_of == s].index[0] for s in sites}
    provinces = inputs.features[inputs.features["code_commune"].isin(communes)]["province"]
    assert len(sites) == 8
    assert provinces.nunique() == 8


# --- scenario grid ---------------------------------------------------------

@pytest.fixture(scope="module")
def small_grid(inputs):
    # pin one weighting: the two-weighting path has test_both_weightings_...
    # and, once the index exists, available_weightings() returns two of them
    return optimize.scenario_grid(
        inputs,
        thresholds=(15,),
        n_max=3,
        candidate_sets=("restricted",),
        weightings=("population",),
        workers=1,
    )


def test_scenario_grid_has_every_n_and_strategy(small_grid):
    assert len(small_grid) == 3 * 4
    assert set(small_grid["scenario"]) == {"restricted_T15_population"}
    assert set(small_grid["strategy"]) == {
        "mclp",
        "capitals",
        "largest_towns",
        "random",
    }
    assert small_grid["coverage_pct"].between(0, 100).all()

    exact = small_grid[small_grid["strategy"] == "mclp"]
    assert (exact["site_ids"].map(len) == exact["N"]).all()
    assert exact["gap"].notna().all()
    # the random baseline is a mean over draws, not a single site set
    assert small_grid[small_grid["strategy"] == "random"]["site_ids"].isna().all()


def test_scenario_grid_keeps_mclp_ahead_of_every_baseline(small_grid):
    pivot = small_grid.pivot_table(
        index="N", columns="strategy", values="coverage_pct"
    )
    assert (pivot["mclp"] >= pivot[["capitals", "largest_towns", "random"]].max(axis=1)).all()


def test_scenario_grid_is_deterministic_across_workers(inputs):
    serial = optimize.scenario_grid(
        inputs, thresholds=(15,), n_max=3, candidate_sets=("restricted",),
        weightings=("population",), workers=1,
    )
    parallel = optimize.scenario_grid(
        inputs, thresholds=(15,), n_max=3, candidate_sets=("restricted",),
        weightings=("population",), workers=3,
    )

    serial_exact = serial[serial["strategy"] == "mclp"].set_index("N")["coverage_pct"]
    parallel_exact = parallel[parallel["strategy"] == "mclp"].set_index("N")["coverage_pct"]
    assert serial_exact.equals(parallel_exact)


def test_both_weightings_run_and_keep_people_separate_from_weight(inputs):
    fake_index = pd.DataFrame(
        {
            "code_commune": inputs.features["code_commune"],
            "ivnc": np.linspace(1.0, 100.0, len(inputs.features)),
        }
    )
    weighted = dataclasses.replace(inputs, ivnc=fake_index)

    grid = optimize.scenario_grid(
        weighted,
        thresholds=(15,),
        n_max=2,
        candidate_sets=("restricted",),
        weightings=("population", "ivnc"),
        workers=1,
    )

    assert set(grid["weighting"]) == {"population", "ivnc"}
    assert {"coverage_pct", "coverage_pct_pop"} <= set(grid.columns)
    assert (grid["covered_pop"] <= config.POP_TOTAL_TTA + 1).all()
    assert (grid["covered_pop"] > 0).all()

    random_ivnc = grid[(grid["weighting"] == "ivnc") & (grid["strategy"] == "random")]
    # the regression: covered_pop must be people, never a re-scaled weight
    assert (random_ivnc["covered_pop"] != random_ivnc["covered_vulnerable_pop"]).all()


# --- written artefacts (Phase 9) -------------------------------------------

@pytest.fixture(scope="module")
def written(tmp_path_factory, inputs, small_grid):
    directory = tmp_path_factory.mktemp("optimisation")
    starts = optimize.lscp_table(
        inputs.demand,
        inputs.matrix,
        inputs.candidates,
        thresholds=(15,),
    )
    paths = optimize.write_outputs(small_grid, starts, inputs, processed=directory)
    return paths


def test_write_outputs_creates_the_three_files(written):
    for path in written.values():
        assert path.exists()
        assert path.stat().st_size > 0


def test_results_parquet_keeps_the_contract_columns(written):
    results = pd.read_parquet(written["results"])
    contract = {
        "scenario", "candidates", "T", "weighting", "N", "strategy",
        "covered_pop", "covered_vulnerable_pop", "coverage_pct",
        "site_ids", "solve_seconds", "gap",
    }

    assert contract <= set(results.columns)
    assert "coverage_pct_std" in results.columns
    assert len(results) == 12
    exact = results[results["strategy"] == "mclp"]
    assert (exact["site_ids"].map(len) == exact["N"]).all()
    assert exact["gap"].notna().all()
    # a naive rule is not a MIP: it must not claim proven optimality
    assert results[results["strategy"] != "mclp"]["gap"].isna().all()


def test_centres_selected_has_a_name_for_every_row(written):
    centres = pd.read_csv(written["centres"], dtype={"code_commune": str, "site_id": str})

    assert centres["name"].notna().all()
    assert (centres["name"].astype(str).str.strip() != "").all()
    assert centres["no_regret_share"].between(0, 1).all()
    assert centres["x"].notna().all() and centres["y"].notna().all()

    exact = centres[centres["scenario"].str.startswith("restricted_T15")]
    assert (exact.groupby(["scenario", "N"]).size() == exact.groupby(["scenario", "N"])["N"].first()).all()


def test_centres_only_contain_existing_sites(written, inputs):
    centres = pd.read_csv(written["centres"], dtype={"site_id": str})
    assert set(centres["site_id"]) <= set(inputs.candidates["site_id"])


def test_no_regret_share_is_one_when_there_is_a_single_scenario(written):
    centres = pd.read_csv(written["centres"], dtype={"site_id": str})
    assert centres["no_regret_share"].eq(1.0).all()


def test_lscp_csv_carries_the_coverable_share(written):
    starts = pd.read_csv(written["lscp"])

    assert set(starts["candidates"]) == {"restricted", "all"}
    assert starts["coverable_pct"].between(0, 100).all()
    assert (starts["n_sites_99pct"] <= starts["n_sites_100pct"]).all()


def test_every_output_column_is_documented(written):
    dictionary = pd.read_csv(config.DICTIONARY)
    documented = set(dictionary["column"])

    for key in ("results", "centres", "lscp"):
        path = written[key]
        frame = pd.read_parquet(path) if path.suffix == ".parquet" else pd.read_csv(path, nrows=1)
        missing = set(frame.columns) - documented
        assert not missing, f"{path.name} has undocumented columns: {sorted(missing)}"
