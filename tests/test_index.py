
import numpy as np
import pandas as pd
import pytest

from src import config
from src import index


def test_normalise_indicator_positive_direction():
    df = pd.DataFrame({"indicator": [0, 1, 2, 3, 4]})
    dictionary = pd.DataFrame({
        "column": ["indicator"],
        "direction": ["+"],
    })

    result = index.normalise_indicator(
        df, dictionary, "indicator"
    )

    assert result.min() == pytest.approx(0)
    assert result.max() == pytest.approx(1)
    assert result.is_monotonic_increasing


def test_normalise_indicator_negative_direction():
    df = pd.DataFrame({"indicator": [0, 1, 2, 3, 4]})
    dictionary = pd.DataFrame({
        "column": ["indicator"],
        "direction": ["-"],
    })

    result = index.normalise_indicator(
        df, dictionary, "indicator"
    )

    assert result.iloc[0] == pytest.approx(1)
    assert result.iloc[-1] == pytest.approx(0)
    assert result.is_monotonic_decreasing


def test_normalise_indicator_log1p():
    df = pd.DataFrame({"indicator": [0, 1, 3, 7, 15]})
    dictionary = pd.DataFrame({
        "column": ["indicator"],
        "direction": ["+"],
    })

    result = index.normalise_indicator(
        df, dictionary, "indicator", transform="log1p"
    )

    assert result.min() == pytest.approx(0)
    assert result.max() == pytest.approx(1)
    assert result.is_monotonic_increasing


def test_normalise_indicator_rejects_negative_log_values():
    df = pd.DataFrame({"indicator": [-1, 0, 1]})
    dictionary = pd.DataFrame({
        "column": ["indicator"],
        "direction": ["+"],
    })

    with pytest.raises(ValueError, match="log1p"):
        index.normalise_indicator(
            df, dictionary, "indicator", transform="log1p"
        )


def test_normalise_indicator_rejects_missing_direction():
    df = pd.DataFrame({"indicator": [1, 2, 3]})
    dictionary = pd.DataFrame({
        "column": ["another_indicator"],
        "direction": ["+"],
    })

    with pytest.raises(ValueError, match="Direction absente"):
        index.normalise_indicator(df, dictionary, "indicator")


def test_indicator_weights_low_sample(monkeypatch):
    monkeypatch.setattr(
        config,
        "INDEX_LOW_SAMPLE_FLAGS",
        {"indicator": "flag_indicator"},
    )

    df = pd.DataFrame({
        "flag_indicator": ["low_sample", "ok", "low_sample"]
    })

    result = index.indicator_weights(df, "indicator")

    assert result.tolist() == [0.5, 1.0, 0.5]


def test_indicator_weights_boolean_flags(monkeypatch):
    monkeypatch.setattr(
        config,
        "INDEX_LOW_SAMPLE_FLAGS",
        {"indicator": "flag_indicator"},
    )

    df = pd.DataFrame({
        "flag_indicator": [True, False, None]
    })

    result = index.indicator_weights(df, "indicator")

    assert result.tolist() == [0.5, 1.0, 1.0]


def test_axis_scores_weighted_mean(monkeypatch):
    monkeypatch.setattr(
        config,
        "INDEX_INDICATORS",
        {
            "A": [
                {"column": "a1"},
                {"column": "a2"},
            ],
            "B": [{"column": "b1"}],
            "C": [{"column": "c1"}],
            "D": [{"column": "d1"}],
        },
    )

    monkeypatch.setattr(config, "INDEX_LOW_SAMPLE_FLAGS", {})

    df = pd.DataFrame({
    "a1": [0.2, 0.4],
    "a2": [0.6, np.nan],
    "b1": [0.5, 0.5],
    "c1": [0.3, 0.3],
    "d1": [0.8, 0.8],
    })
    normalized = pd.DataFrame({
    "a1": [0.2, 0.4],
    "a2": [0.6, 0.4],
    "b1": [0.5, 0.5],
    "c1": [0.3, 0.3],
    "d1": [0.8, 0.8],
    })

    result = index.axis_scores(df, normalized)

    assert result.loc[0, "axis_A"] == pytest.approx(0.4)
    assert result.loc[1, "axis_A"] == pytest.approx(0.4)
    assert result.loc[0, "n_indicators_A"] == 2
    assert result.loc[1, "n_indicators_A"] == 1


def test_aggregate_equal_axis_weights():
    axes = pd.DataFrame({
        "axis_A": [0.2, 0.4],
        "axis_B": [0.4, 0.6],
        "axis_C": [0.6, 0.8],
        "axis_D": [0.8, 1.0],
    })

    result = index.aggregate(axes)

    assert result.iloc[0] == pytest.approx(50)
    assert result.iloc[1] == pytest.approx(70)


def test_aggregate_clips_values_to_valid_range():
    axes = pd.DataFrame({
        "axis_A": [-0.5],
        "axis_B": [0.5],
        "axis_C": [0.5],
        "axis_D": [2.0],
    })

    result = index.aggregate(axes)

    assert 0 <= result.iloc[0] <= 100


def test_classify_returns_five_classes_and_ranks():
    ivnc = pd.Series(range(1, 11))

    classes, ranks = index.classify(ivnc)

    assert set(classes.unique()) == {1, 2, 3, 4, 5}
    assert ranks.iloc[0] == 10
    assert ranks.iloc[-1] == 1
    assert len(classes) == len(ivnc)


def test_profile_returns_valid_categories():
    axes = pd.DataFrame({
        "axis_A": [0.9, 0.1, 0.1],
        "axis_B": [0.1, 0.9, 0.1],
        "axis_C": [0.1, 0.9, 0.1],
        "axis_D": [0.1, 0.1, 0.9],
    })

    result = index.profile(axes)

    assert len(result) == 3
    assert set(result.unique()).issubset({
        "Infrastructure",
        "Human",
        "Enclavement",
    })


def test_pca_weights_are_valid():
    axes = pd.DataFrame({
        "axis_A": np.linspace(0.1, 0.9, 20),
        "axis_B": np.linspace(0.8, 0.2, 20),
        "axis_C": np.linspace(0.2, 0.7, 20),
        "axis_D": np.linspace(0.4, 0.9, 20),
    })

    weights = index.pca_weights(axes)

    assert len(weights) == 4
    assert weights.sum() == pytest.approx(1.0)
    assert (weights >= 0).all()


def test_calculate_pca_index_returns_valid_scores():
    axes = pd.DataFrame({
        "axis_A": np.linspace(0.1, 0.9, 20),
        "axis_B": np.linspace(0.8, 0.2, 20),
        "axis_C": np.linspace(0.2, 0.7, 20),
        "axis_D": np.linspace(0.4, 0.9, 20),
    })

    scores, weights = index.calculate_pca_index(axes)

    assert len(scores) == len(axes)
    assert scores.notna().all()
    assert ((scores >= 0) & (scores <= 100)).all()
    assert weights.sum() == pytest.approx(1.0)


@pytest.mark.skipif(not config.IVNC_INDICATORS_OUT.exists(), reason="run `python -m src.index --indicators-only`")
def test_indicator_scores_rebuild_the_axes_exactly():
    """The per-indicator detail shown on the site adds up to the published axes."""
    detail = pd.read_csv(config.IVNC_INDICATORS_OUT, dtype={"code_commune": str})
    results = pd.read_csv(config.IVNC_OUT, dtype={"code_commune": str}).set_index("code_commune")

    assert len(detail) == len(results) * sum(len(v) for v in config.INDEX_INDICATORS.values())
    assert detail["score"].dropna().between(0, 1).all()
    assert set(detail["weight"]) <= {0.0, 0.5, 1.0}

    detail["weighted"] = detail["score"].fillna(0) * detail["weight"]
    sums = detail.groupby(["code_commune", "axis"])[["weighted", "weight"]].sum()
    rebuilt = (sums["weighted"] / sums["weight"]).unstack("axis")
    for axis in config.INDEX_INDICATORS:
        diff = (rebuilt[axis] - results[f"axis_{axis}"].reindex(rebuilt.index)).abs()
        assert diff.max() < 1e-9, axis
