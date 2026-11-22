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


@needs_census
def test_distance_is_zero_for_urban_communes(table):
    urban = table.loc[table["flag_dist_paved_road_km"] == "estimated"]
    assert len(urban) == 17
    assert (urban["dist_paved_road_km"] == 0).all()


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
def test_validation_table():
    validation = pd.read_csv(DIAGNOSTICS)
    provinces = validation[validation["province"] != validation["province"].iloc[-1]]
    assert len(provinces) == 8
    assert (provinces["loo_abs_error_pp"] >= 0).all()
    assert validation["loo_abs_error_pp"].iloc[-1] < 15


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
    assert int((crosswalk["method"] == "manual").sum()) == len(census.DOUAR_OVERRIDES)


def test_internet_rates_are_internally_consistent():
    rates = census.read_internet_rates()
    assert rates["age"]["15-24"] > rates["age"]["50+"]
    assert rates["niveau_etudes"]["superieur"] > rates["niveau_etudes"]["aucun"]
    assert rates["milieu_sexe"]["urbain_ensemble"] > rates["milieu_sexe"]["rural_ensemble"]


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
