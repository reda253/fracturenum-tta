"""Population grid: clip WorldPop to TTA and calibrate it to the census.

WorldPop models *where* people live inside a commune; the census says *how
many* live there. Calibration multiplies every cell of a commune by one factor
(census / grid sum) so each commune totals its census population while the
internal pattern is preserved.

Outputs
-------
data/interim/worldpop_tta.tif           clipped, uncalibrated, inhabitants/cell
data/interim/worldpop_commune_sums.csv  raw grid sum per commune
data/interim/pop_grid_tta.tif           calibrated, total = POP_TOTAL_TTA
data/processed/pop_grid_qa.csv          factor and flag per commune
data/interim/dem_30m_tta.tif            DEM mosaic, 30 m, EPSG:32630
data/interim/slope_30m_tta.tif          slope in degrees, 30 m, EPSG:32630
data/processed/settlements_tta.gpkg     settlement clusters (trip origins, demand points)
data/processed/population_communes.csv  the layer output: density + settlements + terrain
"""
from __future__ import annotations

import subprocess
import urllib.request
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
from rasterio.warp import Resampling, reproject
from rasterio.windows import from_bounds
from scipy.ndimage import label
from scipy.spatial import cKDTree

from src import config
from src.utils import save_processed

GRID_RAW = config.INTERIM / "worldpop_tta.tif"
GRID_CAL = config.INTERIM / "pop_grid_tta.tif"
SUMS_CSV = config.INTERIM / "worldpop_commune_sums.csv"
QA_CSV = config.PROCESSED / "pop_grid_qa.csv"

DEM_VRT = config.INTERIM / "dem_mosaic.vrt"
DEM_MOSAIC = config.INTERIM / "dem_30m_tta.tif"
SLOPE_30M = config.INTERIM / "slope_30m_tta.tif"
SETTLEMENTS = config.PROCESSED / "settlements_tta.gpkg"
TERRAIN_CSV = config.PROCESSED / "population_communes.csv"

ELEV_MIN, ELEV_MAX = -20.0, 3000.0
SLOPE_MAX = 60.0
MIN_SETTLEMENT_POP = 50.0
EIGHT_CONNECTED = np.ones((3, 3), dtype=int)
SMOD_RURAL_CLASSES = (11, 12, 13)  # GHSL: very low density, low density, rural cluster

FACTOR_MIN, FACTOR_MAX = 0.5, 2.0
TOLERANCE = 0.5  # inhabitants; float32 rounding


# --- source ---------------------------------------------------------------

def download(force: bool = False):
    """Fetch the WorldPop raster if it is not on disk yet."""
    path = config.WORLDPOP_FILE
    if path.exists() and not force:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"downloading {config.WORLDPOP_URL}")
    with urllib.request.urlopen(config.WORLDPOP_URL, timeout=300) as src, path.open("wb") as dst:
        dst.write(src.read())
    print(f"  -> {path} ({path.stat().st_size / 1e6:.1f} MB)")
    return path


# --- clip -----------------------------------------------------------------

def _window(src) -> rasterio.windows.Window:
    """Bounding box clipped to the raster extent.

    ``TTA_BBOX`` carries a 10 km buffer, so it reaches past the raster on every
    side; without clamping GDAL would pad the window with a nodata strip. No
    commune itself lies outside the raster (its northern edge coincides with
    the region's).
    """
    lon_min, lat_min, lon_max, lat_max = config.TTA_BBOX
    bounds = src.bounds
    lon_min, lon_max = max(lon_min, bounds.left), min(lon_max, bounds.right)
    lat_min, lat_max = max(lat_min, bounds.bottom), min(lat_max, bounds.top)
    window = from_bounds(lon_min, lat_min, lon_max, lat_max, src.transform)
    return window.round_offsets().round_lengths()


def read_grid():
    """Clipped grid as (array, transform); nodata becomes NaN."""
    with rasterio.open(config.WORLDPOP_FILE) as src:
        window = _window(src)
        grid = src.read(1, window=window).astype("float32")
        transform = src.window_transform(window)
        nodata = src.nodata
    grid[grid == nodata] = np.nan
    return grid, transform


def commune_index(communes: gpd.GeoDataFrame, shape, transform) -> np.ndarray:
    """Cell -> commune position (1-based), 0 outside every commune.

    Cell-centre assignment, matching the zonal sum, so the totals of the
    clipped raster and of the per-commune sums agree exactly.
    """
    shapes = [(geom, i + 1) for i, geom in enumerate(communes.geometry)]
    return rasterize(
        shapes, out_shape=shape, transform=transform, fill=0, dtype="int32"
    )


def commune_sums(communes, grid, index) -> tuple[np.ndarray, np.ndarray]:
    """Zonal sum and cell count per commune, in commune order."""
    flat = index.ravel()
    values = np.where(np.isfinite(grid), grid, 0.0).astype("float64").ravel()
    sums = np.bincount(flat, weights=values, minlength=len(communes) + 1)[1:]
    counts = np.bincount(flat, minlength=len(communes) + 1)[1:]
    return sums, counts


# --- calibration ----------------------------------------------------------

def calibrate(grid, index, factors) -> np.ndarray:
    """Scale each commune's cells by its factor; outside communes is nodata."""
    lut = np.concatenate([[np.nan], np.asarray(factors, dtype="float64")])
    calibrated = grid.astype("float64") * lut[index]
    calibrated[index == 0] = np.nan
    return calibrated.astype("float32")


def factor_table(communes, sums, counts) -> pd.DataFrame:
    table = communes[["code_commune", "name_fr", "pop_2024"]].copy()
    table["pop_grid_raw"] = sums.round(4)
    table["n_cells"] = counts.astype(int)
    with np.errstate(divide="ignore", invalid="ignore"):
        table["calib_factor"] = np.where(sums > 0, table["pop_2024"] / sums, np.nan)

    # flag vocabulary from the layer-1 plan (observed / estimated / low_sample /
    # missing): the calibrated grid is a model everywhere, so "estimated"; the
    # size of the correction is carried by its own column, not by the flag
    table["factor_out_of_range"] = (
        (table["pop_grid_raw"] > 0)
        & ~table["calib_factor"].between(FACTOR_MIN, FACTOR_MAX)
    )
    table["flag_pop_grid"] = np.where(table["pop_grid_raw"] > 0, "estimated", "missing")
    return table


def check(factors: pd.DataFrame, calibrated: np.ndarray, index: np.ndarray) -> dict:
    errors = {}
    if len(factors) != config.N_COMMUNES:
        errors["n_rows"] = len(factors)

    total = float(np.nansum(calibrated))
    if abs(total - config.POP_TOTAL_TTA) > TOLERANCE:
        errors["grid_total"] = round(total, 2)

    # per-commune re-sum: the check that catches a misaligned factor raster
    flat = index.ravel()
    values = np.where(np.isfinite(calibrated), calibrated, 0.0).astype("float64").ravel()
    recheck = np.bincount(flat, weights=values, minlength=len(factors) + 1)[1:]
    drift = np.abs(recheck - factors["pop_2024"].to_numpy(dtype="float64"))

    no_cells = factors["pop_grid_raw"].to_numpy() <= 0
    if no_cells.any():
        # a commune with no populated cell cannot be calibrated: its census
        # population is missing from the grid and shows up as a drift of exactly
        # its own population, which is expected and flagged
        drift = np.where(no_cells, 0.0, drift)

    worst = float(drift.max()) if len(drift) else 0.0
    if worst > TOLERANCE:
        bad = factors.loc[drift > TOLERANCE, "name_fr"].head(5).tolist()
        errors["commune_drift"] = {"max": round(worst, 2), "examples": bad}

    if factors[factors.pop_grid_raw > 0]["calib_factor"].isna().any():
        errors["factor_nan"] = int(factors["calib_factor"].isna().sum())
    return errors


# --- settlement dispersion -------------------------------------------------

def settlement_clusters(communes, grid, index, transform, min_pop=MIN_SETTLEMENT_POP):
    """Connected populated cells -> one point per settlement.

    Cells of the calibrated grid with population > 0 are grouped with
    8-connectivity (4-connectivity shreds diagonal settlements into chains).
    Clusters below ``min_pop`` are dropped and their population reported.
    """
    populated = np.isfinite(grid) & (grid > 0)
    labels, n = label(populated, structure=EIGHT_CONNECTED)
    if n == 0:
        raise ValueError("the population grid has no populated cell")

    w = np.where(populated, grid, 0.0).astype("float64")
    flat = labels.ravel()
    pop = np.bincount(flat, weights=w.ravel(), minlength=n + 1)
    cells = np.bincount(flat, minlength=n + 1)

    rows = np.broadcast_to(np.arange(grid.shape[0])[:, None], grid.shape)
    cols = np.broadcast_to(np.arange(grid.shape[1])[None, :], grid.shape)
    s_row = np.bincount(flat, weights=(w * rows).ravel(), minlength=n + 1)
    s_col = np.bincount(flat, weights=(w * cols).ravel(), minlength=n + 1)

    # a cluster may straddle a boundary: assign it to the commune holding most
    # of its population, not to whoever owns its centroid
    m = len(communes)
    joint = np.bincount(
        flat * (m + 1) + index.ravel(), weights=w.ravel(), minlength=(n + 1) * (m + 1)
    ).reshape(n + 1, m + 1)

    # column 0 is "outside every commune", columns 1..m are the communes
    best = joint.argmax(axis=1) - 1
    if (best[pop > 0] < 0).any():
        raise ValueError("a settlement cluster lies outside every commune")

    keep = pop >= min_pop
    keep[0] = False

    # a commune whose settlements are all under the threshold keeps its largest
    # one instead of reporting "no settlement"; the flag says it was forced
    fallback = []
    covered = set(best[keep].tolist())
    for position, code in enumerate(communes["code_commune"]):
        if position in covered:
            continue
        candidates = np.nonzero((best == position) & (pop > 0))[0]
        if len(candidates):
            keep[candidates[np.argmax(pop[candidates])]] = True
            fallback.append(code)

    kept = np.nonzero(keep)[0]
    dropped_pop = float(pop[~keep].sum())
    dropped_n = int((~keep).sum()) - 1  # label 0 is "no cluster"

    point = gpd.GeoDataFrame(
        {
            "site_id": kept.astype(int),
            "code_commune": communes["code_commune"].to_numpy()[best[kept]],
            "pop": pop[kept].round(1),
            "n_cells": cells[kept].astype(int),
        },
        geometry=gpd.points_from_xy(
            transform.c + (s_col[kept] / pop[kept] + 0.5) * transform.a,
            transform.f + (s_row[kept] / pop[kept] + 0.5) * transform.e,
        ),
        crs=config.CRS_WGS84,
    ).to_crs(config.CRS_METRIC)
    return point, dropped_pop, dropped_n, fallback


def settlement_features(communes, settlements) -> pd.DataFrame:
    """Two axis-D columns, plus the nearest-neighbour distance of each cluster."""
    coords = np.column_stack([settlements.geometry.x, settlements.geometry.y])
    distances, _ = cKDTree(coords).query(coords, k=2)
    settlements["nn_km"] = distances[:, 1] / 1000.0

    codes = communes["code_commune"].to_numpy()
    counts = settlements.groupby("code_commune").size().reindex(codes, fill_value=0)
    nearest = settlements.groupby("code_commune")["nn_km"].mean().reindex(codes)

    table = pd.DataFrame({"code_commune": codes})
    table["settlements_per_1000"] = (
        counts.to_numpy() / communes["pop_2024"].to_numpy() * 1000
    ).round(3)
    table["settlement_nn_km_mean"] = nearest.to_numpy().round(3)
    table["n_settlements"] = counts.to_numpy()
    for column in ("settlements_per_1000", "settlement_nn_km_mean"):
        table[f"flag_{column}"] = np.where(table[column].isna(), "missing", "observed")
    return table


# --- degree of urbanisation (GHSL SMOD) ------------------------------------

def download_smod() -> Path:
    """Fetch and unpack the GHSL degree-of-urbanisation grid if absent."""
    if config.SMOD_TIF.exists():
        return config.SMOD_TIF
    config.SMOD_DIR.mkdir(parents=True, exist_ok=True)
    if not config.SMOD_ZIP.exists():
        print(f"downloading {config.SMOD_URL}")
        with urllib.request.urlopen(config.SMOD_URL, timeout=600) as src, config.SMOD_ZIP.open("wb") as dst:
            dst.write(src.read())
    with zipfile.ZipFile(config.SMOD_ZIP) as archive:
        for member in archive.namelist():
            if member.endswith(".tif"):
                archive.extract(member, config.SMOD_DIR)
                extracted = config.SMOD_DIR / member
                if extracted != config.SMOD_TIF:
                    extracted.rename(config.SMOD_TIF)
    print(f"  -> {config.SMOD_TIF} ({config.SMOD_TIF.stat().st_size / 1e6:.1f} MB)")
    return config.SMOD_TIF


def smod_rural_share(communes, grid, index, shape, transform) -> np.ndarray:
    """Share of population living in GHSL rural classes (11, 12, 13).

    Class codes are categorical: they are resampled with nearest, never
    averaged. Class 10 is water and is excluded on purpose, so the sea is not
    reported as rural.
    """
    download_smod()
    with rasterio.open(config.SMOD_TIF) as src:
        window = _window(src)
        classes = src.read(1, window=window)
        src_transform = src.window_transform(window)
        nodata = src.nodata

    on_grid = np.zeros(shape, dtype="int16")
    reproject(
        source=classes,
        destination=on_grid,
        src_transform=src_transform,
        src_crs=config.CRS_WGS84,
        src_nodata=nodata,
        dst_transform=transform,
        dst_crs=config.CRS_WGS84,
        dst_nodata=0,
        resampling=Resampling.nearest,
    )
    rural = np.isin(on_grid, SMOD_RURAL_CLASSES).astype("float64")
    share, _ = _weighted(grid, rural, index, len(communes))
    return np.round(share * 100, 2)


def cell_area_km2(transform, height: int) -> np.ndarray:
    """Area of one cell per row, on the sphere, in km2.

    A 3 arc-second cell is 0.00695 km2 at 35.8 N and 0.00722 at 34.5 N, so a
    single constant would bias `density_inhabited` by a few percent.
    """
    radius = 6371.0088
    rows = np.arange(height)
    lat_top = transform.f + rows * transform.e
    lat_bottom = lat_top + transform.e
    delta_lon = abs(transform.a) * np.pi / 180
    band = np.abs(np.sin(np.radians(lat_top)) - np.sin(np.radians(lat_bottom)))
    return radius**2 * delta_lon * band


def populated_area(communes, grid_array, index, transform) -> np.ndarray:
    """Area of each commune's populated cells, in km2."""
    populated = np.isfinite(grid_array) & (grid_array > 0)
    per_row = cell_area_km2(transform, grid_array.shape[0])[:, None]
    areas = np.broadcast_to(per_row, grid_array.shape).astype("float64")
    weights = np.where(populated, areas, 0.0).ravel()
    flat = index.ravel()
    return np.bincount(flat, weights=weights, minlength=len(communes) + 1)[1:]


# --- terrain --------------------------------------------------------------

def download_dem() -> Path:
    """Fetch the Copernicus GLO-30 tiles that are missing."""
    config.DEM_DIR.mkdir(parents=True, exist_ok=True)
    fetched = []
    for tile in config.DEM_TILES:
        path = config.DEM_DIR / f"{tile}.tif"
        if path.exists():
            continue
        url = config.DEM_URL_TEMPLATE.format(tile=tile)
        print(f"downloading {tile}")
        with urllib.request.urlopen(url, timeout=600) as src, path.open("wb") as dst:
            while chunk := src.read(1 << 20):
                dst.write(chunk)
        fetched.append(path)
    if fetched:
        size = sum(p.stat().st_size for p in fetched) / 1e6
        print(f"  -> {len(fetched)} tiles, {size:.0f} MB")
    return config.DEM_DIR


def build_dem() -> Path:
    """Mosaic the Copernicus tiles, clip and reproject to 30 m UTM.

    Mosaic first: slope computed per tile would leave a seam at every degree
    boundary. Project before computing slope: 1 arc-second cells are 30.9 x 24.7
    m here, so degrees-of-arc derivatives are anisotropic and wrong.
    """
    if DEM_MOSAIC.exists():
        return DEM_MOSAIC

    download_dem()
    tiles = [config.DEM_DIR / f"{t}.tif" for t in config.DEM_TILES]
    missing = [t.name for t in tiles if not t.exists()]
    if missing:
        raise FileNotFoundError(f"missing DEM tiles in {config.DEM_DIR}: {missing}")

    subprocess.run(
        ["gdalbuildvrt", "-overwrite", str(DEM_VRT), *[str(t) for t in tiles]],
        check=True,
        capture_output=True,
    )
    with rasterio.open(GRID_RAW) as src:
        bounds = src.bounds
    subprocess.run(
        [
            "gdalwarp", "-overwrite",
            "-t_srs", config.CRS_METRIC,
            "-tr", str(config.DEM_RES_M), str(config.DEM_RES_M),
            "-r", "bilinear",
            "-te_srs", config.CRS_WGS84,
            "-te", str(bounds.left), str(bounds.bottom), str(bounds.right), str(bounds.top),
            "-of", "GTiff",
            "-co", "COMPRESS=LZW", "-co", "TILED=YES", "-co", "BIGTIFF=IF_SAFER",
            str(DEM_VRT), str(DEM_MOSAIC),
        ],
        check=True,
        capture_output=True,
    )
    return DEM_MOSAIC


def terrain_indices(dem: np.ndarray, res: float) -> tuple[np.ndarray, np.ndarray]:
    """Slope in degrees (Horn 3x3) and TRI (Riley 3x3) on the projected DEM."""
    z = np.where(dem < config.DEM_NODATA_THRESHOLD, np.nan, dem).astype("float32")
    p = np.pad(z, 1, mode="constant", constant_values=np.nan)

    a, b, c = p[:-2, :-2], p[:-2, 1:-1], p[:-2, 2:]
    d, f = p[1:-1, :-2], p[1:-1, 2:]
    g, h, i = p[2:, :-2], p[2:, 1:-1], p[2:, 2:]

    dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * res)
    dzdy = ((g + 2 * h + i) - (a + 2 * b + c)) / (8 * res)
    slope = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))

    tri = np.zeros_like(z)
    for neighbour in (a, b, c, d, f, g, h, i):
        tri += (neighbour - z) ** 2
    tri = np.sqrt(tri)
    return slope.astype("float32"), tri.astype("float32")


def warp_to_grid(array, src_transform, shape, dst_transform, resampling=Resampling.average):
    """Project a 30 m UTM array onto the 100 m population grid."""
    dst = np.full(shape, np.nan, dtype="float32")
    reproject(
        source=array,
        destination=dst,
        src_transform=src_transform,
        src_crs=config.CRS_METRIC,
        src_nodata=np.nan,
        dst_transform=dst_transform,
        dst_crs=config.CRS_WGS84,
        dst_nodata=np.nan,
        resampling=resampling,
    )
    return dst


def _weighted(weights, values, index, n):
    """Per-commune weighted mean and weight sum; NaN in either input is dropped."""
    good = np.isfinite(values) & np.isfinite(weights)
    w = np.where(good, weights, 0.0).astype("float64").ravel()
    v = np.where(good, values, 0.0).astype("float64").ravel()
    flat = index.ravel()
    sum_w = np.bincount(flat, weights=w, minlength=n + 1)[1:]
    sum_wv = np.bincount(flat, weights=w * v, minlength=n + 1)[1:]
    with np.errstate(divide="ignore", invalid="ignore"):
        mean = np.where(sum_w > 0, sum_wv / sum_w, np.nan)
    return mean, sum_w


def _share_above(weights, values, index, n, threshold):
    good = np.isfinite(values) & np.isfinite(weights)
    w = np.where(good, weights, 0.0).astype("float64").ravel()
    above = np.where(good & (values > threshold), weights, 0.0).astype("float64").ravel()
    flat = index.ravel()
    sum_w = np.bincount(flat, weights=w, minlength=n + 1)[1:]
    sum_a = np.bincount(flat, weights=above, minlength=n + 1)[1:]
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(sum_w > 0, 100 * sum_a / sum_w, np.nan)


def terrain_features(communes, grid, index, shape, transform) -> pd.DataFrame:
    """The five axis-D terrain columns, weighted by the calibrated population."""
    build_dem()
    with rasterio.open(DEM_MOSAIC) as src:
        dem = src.read(1)
        res = float(src.res[0])
        dem_transform = src.transform

    slope, tri = terrain_indices(dem, res)
    elevation = np.where(dem < config.DEM_NODATA_THRESHOLD, np.nan, dem).astype("float32")
    del dem

    write_raster(SLOPE_30M, slope, dem_transform, crs=config.CRS_METRIC)
    print(f"wrote {SLOPE_30M}")

    elev = warp_to_grid(elevation, dem_transform, shape, transform)
    del elevation
    slp = warp_to_grid(slope, dem_transform, shape, transform)
    del slope
    rug = warp_to_grid(tri, dem_transform, shape, transform)
    del tri

    weights = np.where(np.isfinite(grid), grid, 0.0).astype("float64")
    n = len(communes)

    table = communes[["code_commune", "name_fr"]].copy()
    elev_mean, sum_w = _weighted(weights, elev, index, n)
    table["elev_wmean_m"] = elev_mean.round(1)
    table["slope_wmean_deg"] = _weighted(weights, slp, index, n)[0].round(2)
    table["tri_wmean"] = _weighted(weights, rug, index, n)[0].round(2)
    table["pop_above_800m_pct"] = _share_above(weights, elev, index, n, 800).round(2)
    table["pop_above_1200m_pct"] = _share_above(weights, elev, index, n, 1200).round(2)

    for column in (
        "elev_wmean_m",
        "slope_wmean_deg",
        "tri_wmean",
        "pop_above_800m_pct",
        "pop_above_1200m_pct",
    ):
        table[f"flag_{column}"] = np.where(table[column].isna(), "missing", "observed")

    if (sum_w <= 0).any():
        table.loc[sum_w <= 0, "flag_elev_wmean_m"] = "missing"
    return table


def check_features(table: pd.DataFrame, settlements, dropped_pop: float, grid) -> dict:
    """Acceptance checks for the layer output."""
    errors = {}
    if len(table) != config.N_COMMUNES:
        errors["n_rows"] = len(table)

    for column, low, high in (
        ("elev_wmean_m", ELEV_MIN, ELEV_MAX),
        ("slope_wmean_deg", 0.0, SLOPE_MAX),
        ("tri_wmean", 0.0, np.inf),
        ("pop_above_800m_pct", 0.0, 100.0),
        ("pop_above_1200m_pct", 0.0, 100.0),
        ("settlements_per_1000", 0.0, np.inf),
        ("settlement_nn_km_mean", 0.0, np.inf),
        ("rural_smod_pop_pct", 0.0, 100.0),
        ("density_inhabited", 0.0, np.inf),
    ):
        s = table[column].dropna()
        if len(s) and (s.lt(low).any() or s.gt(high).any()):
            errors[f"{column}_range"] = (round(float(s.min()), 2), round(float(s.max()), 2))

    heavy = table.isna().mean()
    heavy = heavy[heavy > 0.10]
    if len(heavy):
        errors["nan_over_10pct"] = heavy.round(3).to_dict()

    if not table["n_settlements"].gt(0).all():
        errors["communes_without_settlement"] = table.loc[
            table["n_settlements"] <= 0, "name_fr"
        ].tolist()

    if set(settlements["code_commune"]) - set(table["code_commune"]):
        errors["settlement_code_unknown"] = sorted(
            set(settlements["code_commune"]) - set(table["code_commune"])
        )[:5]

    kept = float(settlements["pop"].sum()) + dropped_pop
    if abs(kept - config.POP_TOTAL_TTA) > 5:
        errors["settlement_pop_total"] = round(kept, 1)
    return errors


# --- outputs --------------------------------------------------------------

def write_raster(path, array, transform, crs=config.CRS_WGS84):
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=array.shape[0],
        width=array.shape[1],
        count=1,
        dtype="float32",
        crs=crs,
        transform=transform,
        nodata=np.nan,
        compress="lzw",
    ) as dst:
        dst.write(array, 1)
    return path


def report(table: pd.DataFrame):
    factors = table.loc[table["pop_grid_raw"] > 0, "calib_factor"]
    print("\nfactor distribution")
    print(f"  n          {len(factors)}")
    print(f"  min        {factors.min():.2f}   ({table.loc[factors.idxmin(), 'name_fr']})")
    print(f"  p25        {factors.quantile(0.25):.2f}")
    print(f"  median     {factors.median():.2f}")
    print(f"  p75        {factors.quantile(0.75):.2f}")
    print(f"  max        {factors.max():.2f}   ({table.loc[factors.idxmax(), 'name_fr']})")
    counts = table["flag_pop_grid"].value_counts()
    print("  flags      " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    print(f"  outside    {int(table['factor_out_of_range'].sum())} communes")
    severe = table[table["factor_out_of_range"]].nlargest(8, "calib_factor")
    if len(severe):
        print("\n  largest deviations")
        for row in severe.itertuples():
            print(
                f"    {row.name_fr:24s} grid {row.pop_grid_raw:>10,.0f}"
                f"  census {row.pop_2024:>9,}  factor {row.calib_factor:6.2f}"
            )


def main():
    download()
    communes = gpd.read_file(config.PROCESSED / "communes_ref.gpkg")
    communes = communes.to_crs(config.CRS_WGS84)

    grid, transform = read_grid()
    index = commune_index(communes, grid.shape, transform)

    sums, counts = commune_sums(communes, grid, index)
    masked = np.where(index == 0, np.nan, grid)
    write_raster(GRID_RAW, masked, transform)
    print(f"wrote {GRID_RAW} ({grid.shape[1]}x{grid.shape[0]}, raw total {np.nansum(masked):,.0f})")

    sums_df = communes[["code_commune", "name_fr", "pop_2024"]].copy()
    sums_df["grid_pop"] = sums.round(4)
    sums_df["n_cells"] = counts.astype(int)
    sums_df.to_csv(SUMS_CSV, index=False)
    print(f"wrote {SUMS_CSV}")

    table = factor_table(communes, sums, counts)
    factors = table["calib_factor"].fillna(1.0).to_numpy()  # no_grid_pop: leave counts untouched
    calibrated = calibrate(grid, index, factors)

    errors = check(table, calibrated, index)
    if errors:
        raise SystemExit(f"population grid failed its checks: {errors}")

    write_raster(GRID_CAL, calibrated, transform)
    print(f"wrote {GRID_CAL} (calibrated total {np.nansum(calibrated):,.0f})")

    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    table.to_csv(QA_CSV, index=False)
    print(f"wrote {QA_CSV}")
    report(table)

    terrain = terrain_features(communes, calibrated, index, grid.shape, transform)

    settlements, dropped_pop, dropped_n, fallback = settlement_clusters(
        communes, calibrated, index, transform
    )
    settlements.drop(columns=["nn_km"], errors="ignore").to_file(SETTLEMENTS, driver="GPKG")
    print(
        f"wrote {SETTLEMENTS} ({len(settlements)} clusters, "
        f"{dropped_n} clusters < {MIN_SETTLEMENT_POP:.0f} dropped, "
        f"{dropped_pop:,.0f} inhabitants)"
    )
    if fallback:
        print(f"  forced largest cluster for: {', '.join(fallback)}")
    settlement_table = settlement_features(communes, settlements)
    if fallback:
        settlement_table.loc[
            settlement_table["code_commune"].isin(fallback), "flag_settlements_per_1000"
        ] = "estimated"

    smod = pd.DataFrame(
        {
            "code_commune": communes["code_commune"],
            "rural_smod_pop_pct": smod_rural_share(
                communes, calibrated, index, grid.shape, transform
            ),
        }
    )
    smod["flag_rural_smod_pop_pct"] = np.where(
        smod["rural_smod_pop_pct"].isna(), "missing", "observed"
    )

    features = communes[["code_commune", "name_fr", "pop_2024", "area_km2"]].merge(
        settlement_table, on="code_commune", how="left"
    ).merge(terrain, on=["code_commune", "name_fr"], how="left").merge(
        smod, on="code_commune", how="left"
    )
    features["density_hab_km2"] = (features["pop_2024"] / features["area_km2"]).round(1)
    inhabited = populated_area(communes, calibrated, index, transform)
    features["density_inhabited"] = (
        features["pop_2024"] / np.where(inhabited > 0, inhabited, np.nan)
    ).round(1)
    features["flag_density_inhabited"] = np.where(
        features["density_inhabited"].isna(), "missing", "observed"
    )

    errors = check_features(features, settlements, dropped_pop, calibrated)
    if errors:
        raise SystemExit(f"feature table failed its checks: {errors}")

    front = [
        "code_commune",
        "name_fr",
        "area_km2",
        "density_hab_km2",
        "density_inhabited",
        "n_settlements",
        "settlements_per_1000",
        "settlement_nn_km_mean",
        "elev_wmean_m",
        "slope_wmean_deg",
        "tri_wmean",
        "pop_above_800m_pct",
        "pop_above_1200m_pct",
        "rural_smod_pop_pct",
    ]
    features = features[front + [c for c in features.columns if c not in front]]
    out = save_processed(features, "population_communes")
    print(f"wrote {out} ({len(features)} rows)")
    print(
        f"  elevation  {features.elev_wmean_m.min():.0f}-{features.elev_wmean_m.max():.0f} m, "
        f"slope {features.slope_wmean_deg.min():.1f}-{features.slope_wmean_deg.max():.1f} deg"
    )
    print(
        f"  settlements {int(features.n_settlements.sum())} clusters, "
        f"{features.settlements_per_1000.min():.1f}-{features.settlements_per_1000.max():.1f} per 1000"
    )


if __name__ == "__main__":
    main()
