"""Acceptance checks of the harmonised table (src/harmonize.py).

The first block tests the merge rules on small frames and needs no data. The
second block checks the built table and is skipped until it exists.
"""
import numpy as np
import pandas as pd
import pytest

from src import config
from src import harmonize as hz


# --- unit tests (no data needed) -------------------------------------------
def _ref():
    return pd.DataFrame({
        "code_commune": ["1", "2", "3"],
        "name_fr": ["A", "B", "C"],
        "province": ["P", "P", "Q"],
        "province_code": ["10", "10", "20"],
        "is_urban": [True, False, False],
        "pop_urban_pct": [100.0, 0.0, 0.0],
        "pop_2024": [100, 50, 25],
        "area_km2": [1.0, 2.0, 3.0],
    })


def test_merge_keeps_reference_columns_and_adds_is_rural():
    layer = pd.DataFrame({"code_commune": ["3", "1", "2"], "x_pct": [3.0, 1.0, 2.0]})
    out = hz.merge_layers(_ref(), {"layer": layer})
    assert list(out["code_commune"]) == ["1", "2", "3"]
    assert list(out["x_pct"]) == [1.0, 2.0, 3.0]
    assert list(out["is_rural"]) == [False, True, True]


def test_merge_drops_a_shared_column_only_when_equal():
    same = pd.DataFrame({"code_commune": ["1", "2", "3"], "pop_2024": [100, 50, 25],
                         "y": [1, 2, 3]})
    out = hz.merge_layers(_ref(), {"layer": same})
    assert out.columns.tolist().count("pop_2024") == 1

    different = same.assign(pop_2024=[100, 51, 25])
    with pytest.raises(ValueError, match="pop_2024 differs"):
        hz.merge_layers(_ref(), {"layer": different})


def test_merge_refuses_a_column_defined_twice():
    a = pd.DataFrame({"code_commune": ["1", "2", "3"], "z": [1, 2, 3]})
    b = pd.DataFrame({"code_commune": ["1", "2", "3"], "z": [1, 2, 3]})
    with pytest.raises(ValueError, match="already present"):
        hz.merge_layers(_ref(), {"a": a, "b": b})


def test_merge_refuses_missing_or_extra_codes():
    layer = pd.DataFrame({"code_commune": ["1", "2"], "z": [1, 2]})
    with pytest.raises(ValueError, match="codes differ"):
        hz.merge_layers(_ref(), {"layer": layer})


def test_sparse_columns_accept_only_urban_nan_or_documented_columns():
    df = hz.merge_layers(_ref(), {
        "layer": pd.DataFrame({
            "code_commune": ["1", "2", "3"],
            "rural_only_km": [np.nan, 1.0, 2.0],   # NaN = the urban commune
            "random_gap_pct": [1.0, np.nan, 2.0],  # NaN on a rural commune
        })
    })
    allowed = hz.sparse_columns(df)
    assert "rural_only_km" in allowed
    assert "random_gap_pct" not in allowed
    assert set(hz.ALLOWED_SPARSE) <= allowed


def test_flag_vocabulary_accepts_subtypes_only():
    df = pd.DataFrame({
        "flag_a": ["observed", "estimated_place", "low_sample"],
        "flag_b": ["observed", "True", "missing"],
    })
    bad = hz.check_flags(df)
    assert "flag_a" not in bad
    assert bad["flag_b"] == ["True"]


# --- the built table ---------------------------------------------------------
needs_table = pytest.mark.skipif(
    not config.FEATURES_CSV.exists(), reason="run `python -m src.harmonize` first"
)


@pytest.fixture(scope="module")
def table():
    return pd.read_csv(config.FEATURES_CSV, dtype={"code_commune": str})


@pytest.fixture(scope="module")
def dictionary():
    return pd.read_csv(config.DICTIONARY, dtype=str, keep_default_na=False)


@needs_table
def test_table_passes_all_checks(table, dictionary):
    assert hz.check_features(table, dictionary) == {}


@needs_table
def test_one_row_per_commune_and_exact_population(table):
    assert len(table) == config.N_COMMUNES
    assert table["code_commune"].is_unique
    assert int(table["pop_2024"].sum()) == config.POP_TOTAL_TTA
    assert int(table["is_rural"].sum()) == 129


@needs_table
def test_every_layer_is_present(table):
    for path in config.LAYER_TABLES.values():
        layer = pd.read_csv(path, nrows=0)
        assert set(layer.columns) <= set(table.columns), path.name


@needs_table
def test_rural_only_indicators_are_nan_for_urban_communes_never_zero(table):
    urban = table["is_urban"].astype(bool)
    for column in ("dist_paved_road_km", "dispersed_douar_pop_pct"):
        assert table.loc[urban, column].isna().all()
        assert table.loc[~urban, column].notna().all()


@needs_table
def test_no_imputation_in_harmonize(table):
    # 16 communes have no fixed test: they stay NaN, flagged missing
    no_fixed = table["fixed_dl_mbps_wmed"].isna()
    assert int(no_fixed.sum()) == 16
    assert (table.loc[no_fixed, "flag_fixed_speed"] == "missing").all()


@needs_table
def test_geopackage_matches_the_csv(table):
    gpd = pytest.importorskip("geopandas")
    geo = gpd.read_file(config.FEATURES_GPKG)
    assert len(geo) == len(table)
    assert geo.crs.to_epsg() == 32630
    assert list(geo["code_commune"].astype(str)) == list(table["code_commune"])
