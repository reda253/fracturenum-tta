"""Checks for the commune-level IVNC validation (src/validate_ivnc.py)."""
import numpy as np
import pandas as pd
import pytest

from src import config, validate_ivnc

needs_output = pytest.mark.skipif(
    not validate_ivnc.VALIDATION_OUT.exists(), reason="run `python -m src.validate_ivnc` first"
)


def test_spearman_ci_on_a_monotone_relation():
    x = np.arange(50, dtype=float)
    rho, p, low, high, n = validate_ivnc.spearman_ci(x, x ** 2, n_boot=200)
    assert rho == pytest.approx(1.0)
    assert n == 50 and p < 1e-10
    assert low == pytest.approx(1.0) and high == pytest.approx(1.0)


def test_spearman_ci_drops_missing_and_brackets_rho():
    rng = np.random.default_rng(0)
    x = rng.normal(size=120)
    y = x + rng.normal(size=120)
    y[:5] = np.nan
    rho, _, low, high, n = validate_ivnc.spearman_ci(x, y, n_boot=300)
    assert n == 115
    assert low <= rho <= high


def test_correlations_and_quintiles_on_a_toy_table():
    n = 40
    ivnc = np.linspace(10, 90, n)
    table = pd.DataFrame({
        "ivnc": ivnc,
        "is_rural": np.r_[np.zeros(15, bool), np.ones(25, bool)],
        "comm_deprived_2024_pct": ivnc / 10,
        "poverty_2024_pct": ivnc / 3,
        "mpi_2024": ivnc / 300,
        "internet_use_est_pct": 100 - ivnc,
    })
    result = validate_ivnc.correlations(table)
    assert len(result) == len(validate_ivnc.TARGETS) * 3
    assert result["agrees"].all()
    assert result.loc[result["target"] == "comm_deprived_2024_pct", "independent"].all()
    quint = validate_ivnc.quintiles(table)
    assert list(quint["ivnc_quintile"]) == [1, 2, 3, 4, 5]
    assert quint["n_communes"].sum() == n


@needs_output
def test_published_validation():
    result = pd.read_csv(validate_ivnc.VALIDATION_OUT)
    overall = result[result["group"] == "all"].set_index("target")
    assert set(overall.index) == set(validate_ivnc.TARGETS)
    assert (overall["n"] == config.N_COMMUNES).all()
    assert (overall["ci_low"] <= overall["spearman"]).all()
    assert (overall["spearman"] <= overall["ci_high"]).all()
    # the IVNC goes the expected way against every HCP measure
    assert overall["agrees"].all()
    # the independent target is the only one flagged as such
    assert overall["independent"].sum() == 1
    quint = pd.read_csv(validate_ivnc.QUINTILES_OUT)
    assert len(quint) == 5 and quint["n_communes"].sum() == config.N_COMMUNES
