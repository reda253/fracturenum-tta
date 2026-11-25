"""Acceptance checks for the supplements layer (HCP files sent by the Datathon)."""
import numpy as np
import pandas as pd
import pytest

from src import config, supplements

OUT = config.SUPPLEMENTS_OUT
HAS_RAW = config.DATATHON_DIR.exists() and any(config.DATATHON_DIR.glob(config.POVERTY_GLOB))

needs_output = pytest.mark.skipif(not OUT.exists(), reason="run `make features` first")
needs_features = pytest.mark.skipif(
    not config.FEATURES_CSV.exists(), reason="run `make features` first"
)
needs_raw = pytest.mark.skipif(
    not HAS_RAW, reason="Datathon files missing from data/raw/datathon-data (sent by e-mail)"
)


@pytest.fixture(scope="module")
def table():
    return pd.read_csv(OUT, dtype={"code_commune": str})


@pytest.fixture(scope="module")
def features():
    return pd.read_csv(config.FEATURES_CSV, dtype={"code_commune": str})


@needs_output
def test_rows_keys_and_ranges(table):
    assert len(table) == config.N_COMMUNES
    assert table["code_commune"].is_unique
    for column in [c for c in table.columns if c.endswith("_pct")]:
        values = table[column].dropna()
        assert values.between(0, 100).all(), column
    distances = [c for c in table.columns if c.startswith("dist_") and c.endswith("_km")]
    assert (table[distances].dropna() >= 0).all().all()


@needs_output
def test_poverty_complete_including_tanger(table):
    assert table["poverty_2024_pct"].notna().all()
    assert table["comm_deprived_2024_pct"].notna().all()
    tanger = table.loc[table["code_commune"] == "1511010"]
    assert len(tanger) == 1 and tanger["flag_poverty"].iloc[0] == "observed"


@needs_features
def test_douar_distances_rural_only(features):
    urban = features["is_urban"].astype(bool)
    for column in supplements.DISTANCE_OUT:
        assert features.loc[urban, column].isna().all(), column
        assert features.loc[~urban, column].notna().all(), column
    flags = features.loc[urban, "flag_douar_distances"]
    assert flags.eq("missing").all()


@needs_features
def test_urban_housing_covers_urban_communes(features):
    urban = features["is_urban"].astype(bool)
    assert features.loc[urban, "urb_precarious_housing_pct"].notna().all()
    has_urban_part = features["pop_urban_pct"] > 0
    observed = features["flag_urb_housing"].eq("observed")
    assert (observed == has_urban_part).all()


@needs_features
def test_deprivation_against_internet_estimate(features):
    rho = features["comm_deprived_2024_pct"].corr(
        features["internet_use_est_pct"], method="spearman"
    )
    assert rho < -0.3


def test_douar_distance_weighting(monkeypatch):
    douars = pd.DataFrame({
        "code_douar": ["1", "2", "3"],
        "code_commune": ["A", "A", "B"],
        "population": [100, 300, 50],
    })
    sheet = pd.DataFrame({i: [np.nan] * 3 for i in range(24)})
    sheet[0] = ["1", "2", "3"]
    sheet[8] = [10, 30, 5]
    for column in supplements.DOUAR_DISTANCES:
        sheet[column] = [1.0, 5.0, "X"]
    monkeypatch.setattr(supplements.pd, "read_excel", lambda *args, **kwargs: sheet)
    out = supplements.read_douar_distances(douars, path="in-memory").set_index("code_commune")

    assert out.loc["A", "dist_health_km"] == pytest.approx(4.0)  # (100*1 + 300*5) / 400
    assert out.loc["A", "dist_douar_coverage_pct"] == pytest.approx(100.0)
    assert np.isnan(out.loc["B", "dist_health_km"])
    assert out.loc["B", "dist_douar_coverage_pct"] == pytest.approx(0.0)


def test_fresh_clone_keeps_committed_table(tmp_path, monkeypatch):
    """No private files + committed output -> no crash, output untouched."""
    out = tmp_path / "supplements_communes.csv"
    out.write_text("code_commune\n1\n", encoding="utf-8")
    monkeypatch.setattr(config, "DATATHON_DIR", tmp_path / "absent")
    monkeypatch.setattr(config, "SUPPLEMENTS_OUT", out)
    assert supplements.build_layer() is None
    assert out.read_text(encoding="utf-8") == "code_commune\n1\n"


def test_fresh_clone_without_output_fails_clearly(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATATHON_DIR", tmp_path / "absent")
    monkeypatch.setattr(config, "SUPPLEMENTS_OUT", tmp_path / "none.csv")
    with pytest.raises(FileNotFoundError, match="Datathon files"):
        supplements.build_layer()


def test_validate_needs_harmonised_table(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FEATURES_CSV", tmp_path / "missing.csv")
    with pytest.raises(FileNotFoundError, match="harmonize"):
        supplements.main(["--validate"])


def test_no_import_from_other_layers():
    """supplements only depends on config and utils (team rule)."""
    source = (config.ROOT / "src" / "supplements.py").read_text(encoding="utf-8")
    for layer in ("census", "population", "accessibility", "connectivity", "referential"):
        assert f"from src.{layer} import" not in source
        assert f"from src import {layer}" not in source


def test_validation_signs():
    frame = pd.DataFrame({
        "is_urban": [False] * 12,
        "comm_deprived_2024_pct": np.arange(12, dtype=float),
        "internet_use_est_pct": np.arange(12, 0, -1, dtype=float),
    })
    result = supplements.validate_internet(frame)
    row = result[(result["modelled"] == "internet_use_est_pct") & (result["group"] == "all")]
    assert row["spearman"].iloc[0] == pytest.approx(-1.0)
    assert bool(row["agrees"].iloc[0])


@pytest.mark.skipif(not config.XY_VALIDATION_SUMMARY.exists(),
                    reason="run `python -m src.validate_xy` first")
def test_xy_summary_has_no_coordinates():
    summary = pd.read_csv(config.XY_VALIDATION_SUMMARY)
    banned = {"lat", "lon", "x", "y", "x_wgs84", "y_wgs84", "geometry", "code_douar", "douar"}
    assert not banned & {c.lower() for c in summary.columns}
    assert len(summary) <= 10  # one row per measure, never one per douar


def test_xy_outputs_are_ignored():
    gitignore = (config.ROOT / ".gitignore").read_text(encoding="utf-8")
    dockerignore = (config.ROOT / ".dockerignore").read_text(encoding="utf-8")
    assert "data/interim/xy_*" in gitignore
    assert "data/interim/xy_*" in dockerignore
    assert "data/raw" in dockerignore
