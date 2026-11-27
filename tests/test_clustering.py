"""Checks for the commune typology (docs/plan_typology.md §7)."""
import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import adjusted_rand_score

from src import clustering, config

needs_typology = pytest.mark.skipif(
    not config.TYPOLOGY_OUT.exists(), reason="run `python -m src.clustering` first"
)
needs_profiles = pytest.mark.skipif(
    not config.TYPOLOGY_PROFILES_OUT.exists(),
    reason="run `python -m src.clustering` first",
)


# --- unit -------------------------------------------------------------------
def test_order_types_puts_the_least_vulnerable_first():
    labels = np.array([0, 1, 2, 2])
    ivnc = np.array([10.0, 90.0, 40.0, 50.0])
    ordered = clustering.order_types(labels, ivnc)
    assert ordered[0] == 1          # lowest IVNC -> type 1
    assert ordered[1] == 3          # highest IVNC -> last type
    assert ordered[2] == ordered[3] == 2


def _blobs():
    rng = np.random.default_rng(0)
    centres = np.array([[0, 0, 0, 0], [6, 6, 6, 6], [0, 8, 0, 8]])
    X = np.vstack([rng.normal(centre, 0.25, size=(20, 4)) for centre in centres])
    truth = np.repeat([0, 1, 2], 20)
    return X, truth


def test_fit_recovers_three_separated_blobs():
    X, truth = _blobs()
    labels = clustering.fit(X, 3)
    assert adjusted_rand_score(truth, labels) == 1.0


def test_bootstrap_is_reproducible_with_the_same_seed():
    X, _ = _blobs()
    labels = clustering.fit(X, 3)
    first_aris, first_stability = clustering.bootstrap(X, labels, 3, n=20)
    second_aris, second_stability = clustering.bootstrap(X, labels, 3, n=20)
    assert np.allclose(first_aris, second_aris)
    assert np.allclose(first_stability, second_stability)
    assert first_stability.min() >= 0 and first_stability.max() <= 1


def test_name_types_follows_the_ivnc_order_and_stays_unique():
    profiles = pd.DataFrame({
        "mean_ivnc": [70.0, 20.0, 60.0, 40.0],
        "axis_A": [0.8, 0.4, 0.7, 0.6],
        "axis_B": [0.6, 0.2, 0.7, 0.5],
        "axis_C": [0.7, 0.2, 0.6, 0.5],
        "axis_D": [0.6, 0.1, 0.3, 0.2],
    }, index=[0, 1, 2, 3])
    names = clustering.name_types(profiles)
    assert names[1] == "Urbain connecté"                 # lowest IVNC
    assert names[0] == "Enclavé et sous-équipé"          # highest IVNC, high D
    assert len(set(names)) == 4


def test_middle_types_get_distinct_names_when_a_dominates_b():
    """Real IVNC case: axis A above axis B everywhere, middle types still differ."""
    profiles = pd.DataFrame({
        "mean_ivnc": [27.0, 48.0, 63.0, 67.0],
        "axis_A": [0.45, 0.62, 0.76, 0.78],
        "axis_B": [0.26, 0.53, 0.72, 0.61],
        "axis_C": [0.26, 0.52, 0.67, 0.68],
        "axis_D": [0.11, 0.25, 0.36, 0.62],
    }, index=[0, 1, 2, 3])
    names = clustering.name_types(profiles)
    assert names[1] == "Rural moyennement équipé"
    assert names[2] == "Rural sous-équipé, compétences fragiles"   # largest B - A
    assert len(set(names)) == 4 and not any("(" in n for n in names)


# --- outputs ----------------------------------------------------------------
@needs_typology
def test_typology_table():
    table = pd.read_csv(config.TYPOLOGY_OUT, dtype={"code_commune": str})
    assert len(table) == config.N_COMMUNES
    assert table["code_commune"].is_unique
    assert list(table.columns) == [
        "code_commune", "type", "type_label", "transitional", "type_stability"
    ]
    assert table["type"].between(1, config.TYPOLOGY_K).all()
    assert table["type_stability"].between(0, 1).all()
    assert table["type_label"].notna().all()
    low = table["type_stability"] < clustering.config.TRANSITIONAL_THRESHOLD
    assert (table["transitional"] == low).all()


@needs_profiles
def test_every_type_has_a_label_and_a_policy():
    profiles = pd.read_csv(config.TYPOLOGY_PROFILES_OUT)
    table = pd.read_csv(config.TYPOLOGY_OUT, dtype={"code_commune": str})
    assert len(profiles) == table["type"].nunique()
    assert profiles["policy"].str.len().gt(0).all()
    assert profiles["type_label"].is_unique
    assert int(profiles["n_communes"].sum()) == config.N_COMMUNES
    assert set(profiles["type"]) == set(table["type"])
    for axis in "ABCD":
        assert profiles[f"axis_{axis}"].between(0, 1).all()


def test_describe_attaches_types_by_code_not_by_position():
    """axes and features in different row orders must give the same profile."""
    axes = pd.DataFrame({
        "code_commune": ["b", "a"],
        "axis_A": [0.9, 0.1], "axis_B": [0.9, 0.1],
        "axis_C": [0.9, 0.1], "axis_D": [0.9, 0.1],
    })
    features = pd.DataFrame({
        "code_commune": ["a", "b"],
        "province": ["P1", "P2"],
        "pop_2024": [1000, 10],
    })
    ivnc = pd.Series({"a": 10.0, "b": 90.0})
    labels = np.array([2, 1])  # in the order of ``axes``: b -> 2, a -> 1

    profiles = clustering.describe(labels, ivnc, axes, features).set_index("type")

    assert profiles.loc[1, "population"] == 1000      # commune a
    assert profiles.loc[2, "population"] == 10        # commune b
    assert profiles.loc[1, "axis_A"] == pytest.approx(0.1)
    assert profiles.loc[2, "mean_ivnc"] == pytest.approx(90.0)


@pytest.mark.skipif(not config.TYPOLOGY_PROFILES_OUT.exists(), reason="run src.clustering first")
def test_profiles_agree_with_the_typology_table():
    profiles = pd.read_csv(config.TYPOLOGY_PROFILES_OUT)
    table = pd.read_csv(config.TYPOLOGY_OUT, dtype={"code_commune": str})
    features = pd.read_csv(config.FEATURES_CSV, dtype={"code_commune": str})
    merged = table.merge(features[["code_commune", "pop_2024"]], on="code_commune")
    expected = merged.groupby("type")["pop_2024"].sum()
    assert profiles.set_index("type")["population"].to_dict() == expected.to_dict()
