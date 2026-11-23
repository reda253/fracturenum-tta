"""Acceptance checks for the census layer (M1)."""
import numpy as np
import pandas as pd
import pytest

from src import census, config

CENSUS = config.CENSUS_OUT
DOUARS = config.DOUARS_OUT
DIAGNOSTICS = config.INTERNET_VALIDATION

needs_census = pytest.mark.skipif(
    not CENSUS.exists(), reason="run `make features` first"
)
needs_douars = pytest.mark.skipif(
    not DOUARS.exists(), reason="run `make features` first"
)


@pytest.fixture(scope="module")
def table():
    return pd.read_csv(CENSUS, dtype={"code_commune": str})


@pytest.fixture(scope="module")
def reference():
    return census.read_reference()


@pytest.fixture(scope="module")
def rates():
    return census.read_internet_rates()


@needs_census
def test_row_count_and_keys(table, reference):
    assert len(table) == config.N_COMMUNES
    assert table["code_commune"].is_unique
    assert set(table["code_commune"]) == set(reference["code_commune"])


@needs_census
def test_totals_match_hcp(table):
    assert int(table["pop_2024"].sum()) == config.POP_TOTAL_TTA
    assert int(table["households_2024"].sum()) == 1_048_860
    # establishments_per_1000 is rounded to 2 decimals, so allow the rounding noise
    rebuilt = table["establishments_per_1000"].mul(table["pop_2024"]).sum() / 1000
    assert abs(rebuilt - 145_036) < 25


@needs_census
def test_province_totals(table, reference):
    merged = table.merge(reference[["code_commune", "province"]], on="code_commune")
    totals = merged.groupby("province")["pop_2024"].sum().astype(int).to_dict()
    assert totals == config.PROVINCE_POP


@needs_census
def test_rate_ranges(table):
    percent = [
        column
        for column in table.columns
        if column.endswith("_pct") and not column.startswith("flag_")
    ]
    for column in percent:
        values = table[column].dropna()
        assert values.between(0, 100).all(), column
    for column in ("pop_2024", "households_2024"):
        assert table[column].ge(0).all()


@needs_census
def test_structural_missing_is_documented(table):
    documented = census.STRUCTURAL_MISSING
    heavy = table.isna().mean()
    heavy = heavy[heavy > 0.10]
    assert set(heavy.index) <= documented


@needs_census
def test_every_column_has_a_dictionary_row(table):
    dictionary = pd.read_csv(config.DATA / "dictionary.csv", dtype=str)
    assert table.columns.isin(dictionary["column"]).all()
    assert dictionary["column"].is_unique


@needs_census
def test_flags_are_known_values(table):
    flags = [column for column in table.columns if column.startswith("flag_")]
    allowed = {"observed", "estimated", "low_sample", "missing"}
    for column in flags:
        assert set(table[column].dropna()) <= allowed, column


@needs_census
def test_derived_indicators(table):
    assert table["primary_or_less_pct"].ge(table["no_schooling_pct"]).all()
    assert table["illiteracy_10p_f_pct"].ge(table["illiteracy_10p_m_pct"]).all()
    assert np.allclose(
        table["illiteracy_gender_gap_pts"],
        table["illiteracy_10p_f_pct"] - table["illiteracy_10p_m_pct"],
        atol=0.01,
    )
    assert table["establishments_per_1000"].between(0, 500).all()
    rural = table.dropna(subset=["dispersed_douar_pop_pct"])
    assert len(rural) == 129
    assert rural["dispersed_douar_pop_pct"].between(0, 100).all()


@needs_census
def test_distance_is_missing_for_urban_communes(table):
    # the HCP publishes no distance for urban communes: never 0 (point 7.3)
    missing = table.loc[table["flag_dist_paved_road_km"] == "missing"]
    assert len(missing) == 17
    assert missing["dist_paved_road_km"].isna().all()
    assert int(table["dist_paved_road_km"].isna().sum()) == 17
    assert int(table["dist_paved_road_km"].eq(0).sum()) == 1  # one rural commune


@needs_census
def test_partial_douar_coverage_is_flagged(table):
    partial = table["douar_pop_coverage_pct"] < census.LOW_SAMPLE_COVERAGE
    assert int(partial.sum()) == 20
    flagged = table.loc[table["flag_dispersed_douar_pop_pct"] == "low_sample"]
    assert set(flagged["code_commune"]) == set(table.loc[partial, "code_commune"])
    # the 17 urban communes stay ``missing``, not low_sample
    assert int((table["flag_dispersed_douar_pop_pct"] == "missing").sum()) == 17


@needs_census
def test_internet_estimate_is_calibrated(table, rates, reference):
    merged = table.merge(reference[["code_commune", "province"]], on="code_commune")
    for province, group in merged.groupby("province"):
        weighted = np.average(group["internet_use_est_pct"], weights=group["pop_2024"])
        assert weighted == pytest.approx(rates["province"][province], abs=0.02)

    region = np.average(merged["internet_use_est_pct"], weights=merged["pop_2024"])
    assert region == pytest.approx(config.INTERNET_REGION_PCT, abs=0.05)


@needs_census
def test_internet_estimate_is_consistent(table):
    assert table["internet_use_est_pct"].between(0, 100).all()
    assert table["internet_use_f_est_pct"].between(0, 100).all()
    assert table["internet_use_m_est_pct"].between(0, 100).all()
    assert np.allclose(
        table["internet_gender_gap_est_pts"],
        table["internet_use_f_est_pct"] - table["internet_use_m_est_pct"],
        atol=0.01,
    )
    assert (table["internet_gender_gap_est_pts"] < 0).all()  # HCP: men use more


@needs_census
def test_gender_gap_close_to_hcp(table):
    # HCP region: 52.0% of women, 57.1% of men -> -5.1 points (point 7.1)
    weights = table["pop_2024"]
    gap = np.average(table["internet_gender_gap_est_pts"], weights=weights)
    assert -7.0 < gap < -3.5
    observed = config.INTERNET_REGION_FEMALE_PCT - config.INTERNET_REGION_MALE_PCT
    assert gap == pytest.approx(observed, abs=1.0)


@needs_census
def test_ict_estimates_are_calibrated(table, rates, reference):
    merged = table.merge(reference[["code_commune", "province"]], on="code_commune")
    for column, dimension, total in (
        ("mobile_own_est_pct", "mobile_province", config.MOBILE_REGION_PCT),
        ("computer_own_est_pct", "ordinateur_province", config.COMPUTER_REGION_PCT),
    ):
        assert merged[column].between(0, 100).all()
        for province, group in merged.groupby("province"):
            weighted = np.average(group[column], weights=group["pop_2024"])
            assert weighted == pytest.approx(rates[dimension][province], abs=0.02)
        region = np.average(merged[column], weights=merged["pop_2024"])
        assert region == pytest.approx(total, abs=0.05)


def test_internet_estimates_are_never_index_inputs():
    # point 7.7: an estimate with an axis would make the index circular
    dictionary = pd.read_csv(config.DATA / "dictionary.csv", dtype=str)
    estimates = dictionary[
        dictionary["column"].str.contains(r"_est_(?:pct|pts)$", regex=True)
    ]
    assert len(estimates) >= 5
    assert estimates["axis"].isna().all(), estimates["column"].tolist()


@needs_census
def test_validation_table():
    validation = pd.read_csv(DIAGNOSTICS)
    provinces = validation[validation["province"] != validation["province"].iloc[-1]]
    assert len(provinces) == 8
    assert (provinces["loo_abs_error_pp"] >= 0).all()
    assert validation["loo_abs_error_pp"].iloc[-1] < 15


def test_ict_validation_table():
    if not config.ICT_VALIDATION.exists():
        pytest.skip("run `make features` first")
    validation = pd.read_csv(config.ICT_VALIDATION)
    assert set(validation["indicator"]) == {"mobile", "ordinateur"}
    for indicator, group in validation.groupby("indicator"):
        provinces = group[~group["province"].str.startswith("MAE")]
        assert len(provinces) == 8
        assert (provinces["loo_abs_error_pp"] >= 0).all()
        assert group["loo_abs_error_pp"].iloc[-1] < 10


@needs_douars
def test_douars_table():
    douars = pd.read_csv(DOUARS, dtype={"code_commune": str, "code_douar": str})
    assert 3_000 < len(douars) < 3_050
    assert douars["code_commune"].nunique() == 129
    assert douars["code_douar"].is_unique
    assert douars["population"].ge(0).all()
    assert set(douars["douar_type"].unique()) <= {
        "دوار مجمع", "دوار مجزأ", "دوار مشتت"
    }


def test_douar_crosswalk_is_one_to_one():
    if not config.DOUARS_XWALK.exists():
        pytest.skip("run `make features` first")
    crosswalk = pd.read_csv(config.DOUARS_XWALK, dtype={"hcp_code": str})
    assert len(crosswalk) == 129
    assert crosswalk["hcp_code"].is_unique
    assert crosswalk["method"].isin(["auto", "manual"]).all()
    assert int((crosswalk["method"] == "manual").sum()) == len(
        census._read_douar_overrides()
    )


def test_internet_rates_are_internally_consistent():
    rates = census.read_internet_rates()
    assert rates["age"]["15-24"] > rates["age"]["50+"]
    assert rates["niveau_etudes"]["superieur"] > rates["niveau_etudes"]["aucun"]
    assert rates["milieu_sexe"]["urbain_ensemble"] > rates["milieu_sexe"]["rural_ensemble"]
    assert rates["age_sexe"]["25-34_masculin"] > rates["age_sexe"]["25-34_feminin"]
    assert (
        rates["niveau_etudes_sexe"]["aucun_feminin"]
        < rates["niveau_etudes_sexe"]["aucun_masculin"]
    )
    assert rates["mobile_province"]["Tanger-Assilah"] > rates["mobile_province"]["Chefchaouen"]
    assert (
        rates["ordinateur_province"]["Tanger-Assilah"]
        > rates["ordinateur_province"]["Fahs-Anjra"]
    )


def test_conventional_signs_become_nan():
    assert np.isnan(census._to_float("…"))
    assert np.isnan(census._to_float("."))
    assert np.isnan(census._to_float("-"))
    assert census._to_float("1 234,5") == 1234.5


def test_arabic_normalisation():
    assert census._norm_ar("أزلا") == census._norm_ar("ازلا")
    assert census._norm_ar("الزينات") == census._norm_ar("زينات")


def test_cee_code_rebuilds_the_hcp_code():
    row = pd.Series({0: "01", 1: "051", 2: "01", 4: "01"})
    assert census._cee_code(row) == "10510101"
    row = pd.Series({0: "01", 1: "511", 2: "01", 4: "03"})
    assert census._cee_code(row) == "15110103"
