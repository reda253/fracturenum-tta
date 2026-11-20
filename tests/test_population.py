import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import rasterio

from src import config
from src.population import (
    DEM_MOSAIC,
    SETTLEMENTS,
    FACTOR_MAX,
    FACTOR_MIN,
    GRID_CAL,
    GRID_RAW,
    QA_CSV,
    SLOPE_30M,
    TERRAIN_CSV,
    read_grid,
    commune_index,
)

REF = config.PROCESSED / "communes_ref.gpkg"
needs_grid = pytest.mark.skipif(
    not (GRID_CAL.exists() and QA_CSV.exists()), reason="run `make features` first"
)
needs_worldpop = pytest.mark.skipif(
    not config.WORLDPOP_FILE.exists(), reason="raw WorldPop missing; run `make data`"
)
needs_dem_mosaic = pytest.mark.skipif(
    not DEM_MOSAIC.exists(), reason="30 m DEM missing; run `make features` with the tiles present"
)


@pytest.fixture(scope="module")
def qa():
    return pd.read_csv(QA_CSV, dtype={"code_commune": str})


@needs_grid
def test_raster_geometry():
    with rasterio.open(GRID_CAL) as src:
        assert src.crs.to_string() == config.CRS_WGS84
        assert src.count == 1
        assert src.nodata is not None and np.isnan(src.nodata)
        res = src.res
    assert res[0] == pytest.approx(config.WORLDPOP_RES_DEG, rel=1e-6)
    assert res[1] == pytest.approx(config.WORLDPOP_RES_DEG, rel=1e-6)


@needs_grid
def test_calibrated_total_is_exact():
    with rasterio.open(GRID_CAL) as src:
        arr = src.read(1, masked=True)
    assert abs(float(arr.sum()) - config.POP_TOTAL_TTA) <= 1.0
    assert not (arr.compressed() < 0).any()


@needs_grid
def test_uncalibrated_total_matches_qa(qa):
    with rasterio.open(GRID_RAW) as src:
        raw = src.read(1, masked=True)
    assert abs(float(raw.sum()) - qa["pop_grid_raw"].sum()) <= 1.0


@needs_grid
def test_qa_one_row_per_commune(qa):
    assert len(qa) == config.N_COMMUNES
    assert qa["code_commune"].is_unique
    ref = gpd.read_file(REF)
    assert set(qa["code_commune"]) == set(ref["code_commune"])


@needs_grid
def test_factors_are_positive_and_flagged(qa):
    usable = qa["pop_grid_raw"] > 0
    assert qa.loc[usable, "calib_factor"].gt(0).all()
    assert qa.loc[usable, "calib_factor"].notna().all()
    assert set(qa["flag_pop_grid"]) <= {"estimated", "missing"}
    inside = qa.loc[usable, "calib_factor"].between(FACTOR_MIN, FACTOR_MAX)
    assert qa.loc[usable, "factor_out_of_range"].equals(~inside)


@needs_grid
@needs_worldpop
def test_every_commune_resums_to_its_census(qa):
    """The check that catches a misaligned factor raster."""
    ref = gpd.read_file(REF).to_crs(config.CRS_WGS84)
    grid, transform = read_grid()
    grid = np.where(np.isfinite(grid), grid, 0.0)

    ref = ref.set_index("code_commune").loc[qa["code_commune"]].reset_index()
    index = commune_index(ref, grid.shape, transform)
    factors = qa["calib_factor"].fillna(1.0).to_numpy()
    lut = np.concatenate([[0.0], factors])
    calibrated = grid * lut[index]

    flat = index.ravel()
    resum = np.bincount(
        flat, weights=calibrated.astype("float64").ravel(), minlength=len(ref) + 1
    )[1:]
    usable = (qa["pop_grid_raw"] > 0).to_numpy()
    drift = np.abs(resum - qa["pop_2024"].to_numpy(dtype="float64"))[usable]
    assert drift.max() <= 0.5


# --- terrain --------------------------------------------------------------

needs_terrain = pytest.mark.skipif(
    not TERRAIN_CSV.exists(), reason="run `make features` first"
)


@pytest.fixture(scope="module")
def terrain():
    return pd.read_csv(TERRAIN_CSV, dtype={"code_commune": str})


@needs_terrain
def test_terrain_table_shape(terrain):
    assert len(terrain) == config.N_COMMUNES
    assert terrain["code_commune"].is_unique
    ref = gpd.read_file(REF)
    assert set(terrain["code_commune"]) == set(ref["code_commune"])
    assert terrain[["elev_wmean_m", "slope_wmean_deg", "tri_wmean"]].notna().all().all()


@needs_terrain
def test_terrain_ranges(terrain):
    assert terrain["elev_wmean_m"].between(-20, 3000).all()
    assert terrain["slope_wmean_deg"].between(0, 60).all()
    assert terrain["tri_wmean"].ge(0).all()
    assert terrain["pop_above_800m_pct"].between(0, 100).all()
    assert terrain["pop_above_1200m_pct"].between(0, 100).all()
    # shares are nested by construction
    assert (terrain["pop_above_1200m_pct"] <= terrain["pop_above_800m_pct"] + 1e-9).all()


@needs_terrain
def test_terrain_anchors(terrain):
    by_name = terrain.set_index("name_fr")
    assert by_name.loc["Tanger", "elev_wmean_m"] < 200
    assert by_name.loc["Martil", "elev_wmean_m"] < 100
    assert by_name.loc["Issaguen", "elev_wmean_m"] > 1000
    assert by_name.loc["Issaguen", "pop_above_1200m_pct"] > 50
    assert by_name.loc["Chefchaouen", "elev_wmean_m"] > 300


@needs_terrain
def test_terrain_flags_are_observed(terrain):
    flags = [f"flag_{c}" for c in (
        "elev_wmean_m",
        "slope_wmean_deg",
        "tri_wmean",
        "pop_above_800m_pct",
        "pop_above_1200m_pct",
    )]
    assert (terrain[flags] == "observed").all().all()


@needs_terrain
def test_density_matches_census_and_area(terrain):
    expected = terrain["pop_2024"] / terrain["area_km2"]
    # density is stored rounded to one decimal
    assert np.allclose(terrain["density_hab_km2"], expected, rtol=1e-3, atol=0.1)


@needs_terrain
def test_density_inhabited_is_denser_than_the_commune(terrain):
    # the populated footprint is a subset of the commune, so it cannot be sparser
    assert terrain["density_inhabited"].gt(0).all()
    assert (terrain["density_inhabited"] >= terrain["density_hab_km2"]).all()
    assert (terrain["flag_density_inhabited"] == "observed").all()


@needs_terrain
@needs_dem_mosaic
def test_terrain_rasters_exist():
    with rasterio.open(DEM_MOSAIC) as dem:
        assert dem.crs.to_string() == config.CRS_METRIC
        assert dem.res[0] == pytest.approx(config.DEM_RES_M, abs=1)
    with rasterio.open(SLOPE_30M) as slope:
        assert slope.crs.to_string() == config.CRS_METRIC
        assert slope.res[0] == pytest.approx(config.DEM_RES_M, abs=1)


# --- settlement dispersion -------------------------------------------------

needs_settlements = pytest.mark.skipif(
    not SETTLEMENTS.exists(), reason="run `make features` first"
)


@needs_settlements
def test_settlements_file():
    points = gpd.read_file(SETTLEMENTS)
    assert points.crs.to_string() == config.CRS_METRIC
    assert len(points) > 500
    assert points["site_id"].is_unique
    assert points["pop"].gt(0).all()
    ref = gpd.read_file(REF)
    assert set(points["code_commune"]) <= set(ref["code_commune"])


@needs_settlements
def test_settlement_population_is_accounted_for():
    points = gpd.read_file(SETTLEMENTS)
    # clusters under 50 inhabitants hold the remainder; the kept share must be
    # the bulk of the region and never exceed the census total
    kept = float(points["pop"].sum())
    assert 0.90 * config.POP_TOTAL_TTA < kept <= config.POP_TOTAL_TTA + 1


@needs_terrain
def test_settlement_features(terrain):
    assert terrain["n_settlements"].gt(0).all()
    assert terrain["settlements_per_1000"].ge(0).all()
    assert terrain["settlement_nn_km_mean"].ge(0).all()
    by_name = terrain.set_index("name_fr")
    # urban communes: a handful of clusters per 1000 inhabitants
    assert by_name.loc["Tanger", "settlements_per_1000"] < 0.5
    # dispersed rural communes: an order of magnitude more per inhabitant
    assert by_name.loc["Abdelghaya Souahel", "settlements_per_1000"] > 1.5
    assert (
        by_name.loc["Tanger", "settlements_per_1000"]
        < 0.1 * by_name.loc["Abdelghaya Souahel", "settlements_per_1000"]
    )


# --- degree of urbanisation ------------------------------------------------

@needs_terrain
def test_rural_smod(terrain):
    column = "rural_smod_pop_pct"
    assert terrain[column].between(0, 100).all()
    assert terrain[column].notna().all()
    assert (terrain[f"flag_{column}"] == "observed").all()

    by_name = terrain.set_index("name_fr")
    assert by_name.loc["Tétouan", column] < 20
    assert by_name.loc["Tanger", column] < 40
    assert by_name.loc["Bni Bchir", column] > 80

    # two independent rurality measures must agree
    from scipy.stats import spearmanr

    rho, _ = spearmanr(terrain[column], terrain["settlements_per_1000"])
    assert rho > 0.5
