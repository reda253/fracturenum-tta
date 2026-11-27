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
