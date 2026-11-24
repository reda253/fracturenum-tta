"""M3 - Connectivity layer (Ookla, OpenCellID, ANRT context).

Run with ``python -m src.connectivity``.

* ``python -m src.connectivity --download``    download + clip the raw sources
  (called by ``src/collect.py`` through ``download()``).
* ``python -m src.connectivity``               build the commune table.
* ``python -m src.connectivity --dictionary``  append our columns to
  ``data/dictionary.csv`` (only the missing ones).

Outputs
-------
* ``data/processed/connectivity_communes.csv``   one row per commune, rates and
  flags only (no raw counts).
* ``data/processed/connectivity_anrt_context.csv``  national / urban / rural
  context, NOT attached to communes.
* ``data/processed/connectivity_validation_province.csv``  provincial check.
* ``data/interim/connectivity_qa.csv``           raw counts used for QA.
* ``data/interim/connectivity_ookla_quarterly.csv``  per quarter, QA only.

Interpretation rules
--------------------
* A missing value stays NaN and gets a flag. It is never written as 0.
* Ookla gives *measured performance where people ran a test*, not network
  coverage. ``*_measured_pop_pct`` is the share of the commune population
  living in a tile that has at least one test.
* OpenCellID gives *recorded cells* (crowd-sourced, estimated positions). No
  record does not mean no coverage.
* ANRT figures are national / urban / rural only. They are never copied to
  communes.
"""
from __future__ import annotations

import argparse
import math
import os
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import INTERIM, PROCESSED, RAW, TTA_BBOX
from src.utils import wmedian

# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------
DATA = PROCESSED.parent
CROSSWALKS = DATA / "crosswalks"
DICTIONARY = DATA / "dictionary.csv"

COMMUNES_FILE = PROCESSED / "communes_ref.gpkg"
POP_GRID = INTERIM / "pop_grid_tta.tif"

OUT_COMMUNES = PROCESSED / "connectivity_communes.csv"
OUT_ANRT = PROCESSED / "connectivity_anrt_context.csv"
OUT_PROVINCE = PROCESSED / "connectivity_validation_province.csv"
OUT_QA = INTERIM / "connectivity_qa.csv"
OUT_QUARTERLY = INTERIM / "connectivity_ookla_quarterly.csv"
ANRT_CROSSWALK = CROSSWALKS / "anrt_tic_2024.csv"
HCP_RATES = CROSSWALKS / "hcp_internet_rates.csv"  # written by M1

CRS_WGS84 = "EPSG:4326"
CRS_METRIC = "EPSG:32630"

KINDS = ("mobile", "fixed")
QUARTERS = [(2025, 1), (2025, 2), (2025, 3), (2025, 4), (2026, 1), (2026, 2), (2026, 3)]
RECENT = [(2025, 4), (2026, 1), (2026, 2), (2026, 3)]  # "current" value
TREND_EARLY = [(2025, 1), (2025, 2)]
TREND_LATE = [(2026, 2), (2026, 3)]

MIN_TESTS = 30  # plan: at least 30 tests ...
MIN_DEVICES = 10  # ... and at least 10 devices
CLIP_ZOOM = 10  # quadkey prefix length used to clip the global files

OCID_MCC = 604
OCID_MIN_SAMPLES = 2  # Keep cells with at least two sample.
OCID_MIN_UPDATED = 1514764800  # 2018-01-01 UTC
OCID_FALLBACK = INTERIM / "opencellid_tta.parquet"  # Regional snapshot; not used by the current loader.
SITE_RADIUS_M = 150.0
FOUR_G = ("LTE", "NR")
FAR_KM = (3, 5, 10)

# Compute distance indicators only when the region has at least 100 4G sites.
OCID_MIN_4G_SITES_FOR_DISTANCE = 100

OCID_COLUMNS = ["radio", "mcc", "net", "area", "cell", "unit", "lon", "lat", "range",
                "samples", "changeable", "created", "updated", "averageSignal"]

FEATURE_COLUMNS = [
    "mobile_dl_mbps_wmed", "mobile_ul_mbps_wmed", "mobile_lat_ms_wmed",
    "fixed_dl_mbps_wmed", "fixed_presence_pop_pct", "mobile_measured_pop_pct",
    "mobile_tests_per_1000", "mobile_dl_trend_pct",
]
FLAG_COLUMNS = ["flag_mobile_speed", "flag_fixed_speed"]


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def bbox_lonlat():
    """TTA bounding box as (lon_min, lat_min, lon_max, lat_max), sanity-checked."""
    a, b, c, d = (float(v) for v in TTA_BBOX)
    lon_min, lon_max = sorted((a, c))
    lat_min, lat_max = sorted((b, d))
    if not (-10 < lon_min < lon_max < -2 and 33 < lat_min < lat_max < 37):
        raise ValueError(f"TTA_BBOX={TTA_BBOX} is not (lon_min, lat_min, lon_max, lat_max)")
    return lon_min, lat_min, lon_max, lat_max


def _wmed(values, weights):
    """Population-weighted median, NaN when nothing can be weighted."""
    v = np.asarray(values, dtype=float)
    w = np.asarray(weights, dtype=float)
    ok = np.isfinite(v) & np.isfinite(w) & (w > 0)
    if not ok.any():
        return float("nan")
    return float(wmedian(v[ok], w[ok]))


def _wmean(values, weights):
    v = np.asarray(values, dtype=float)
    w = np.asarray(weights, dtype=float)
    ok = np.isfinite(v) & np.isfinite(w) & (w > 0)
    if not ok.any():
        return float("nan")
    return float(np.average(v[ok], weights=w[ok]))


def quality_flag(tests, devices, value):
    """observed / low_sample / missing (names from the shared rules, section 0.3)."""
    tests = np.asarray(tests, dtype=float)
    devices = np.asarray(devices, dtype=float)
    value = np.asarray(value, dtype=float)
    out = np.where((tests < MIN_TESTS) | (devices < MIN_DEVICES), "low_sample", "observed")
    return np.where((tests <= 0) | np.isnan(value), "missing", out)


# --------------------------------------------------------------------------
# Download and clip (Ookla, OpenCellID)
# --------------------------------------------------------------------------
def lonlat_to_tile(lon, lat, zoom):
    n = 2 ** zoom
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)
    return min(max(x, 0), n - 1), min(max(y, 0), n - 1)


def tile_to_quadkey(x, y, zoom):
    digits = []
    for i in range(zoom, 0, -1):
        mask = 1 << (i - 1)
        digits.append(str((1 if x & mask else 0) + (2 if y & mask else 0)))
    return "".join(digits)


def bbox_quadkey_prefixes(bbox, zoom=CLIP_ZOOM):
    lon_min, lat_min, lon_max, lat_max = bbox
    x0, y0 = lonlat_to_tile(lon_min, lat_max, zoom)  # north-west corner
    x1, y1 = lonlat_to_tile(lon_max, lat_min, zoom)  # south-east corner
    return sorted({tile_to_quadkey(x, y, zoom)
                   for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)})


def region_path(kind, year, quarter):
    return INTERIM / f"ookla_region_{kind}_{year}_Q{quarter}.parquet"


def ookla_url(kind, year, quarter):
    month = {1: 1, 2: 4, 3: 7, 4: 10}[quarter]
    return ("https://ookla-open-data.s3.amazonaws.com/parquet/performance/"
            f"type={kind}/year={year}/quarter={quarter}/"
            f"{year}-{month:02d}-01_performance_{kind}_tiles.parquet")


def _http_download(url, destination, retries=3):
    import requests

    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_suffix(destination.suffix + ".part")
    for attempt in range(1, retries + 1):
        try:
            with requests.get(url, stream=True, timeout=60) as response:
                response.raise_for_status()
                with open(tmp, "wb") as handle:
                    for chunk in response.iter_content(chunk_size=1 << 20):
                        handle.write(chunk)
            tmp.replace(destination)
            return
        except Exception:
            if attempt == retries:
                raise
            time.sleep(5 * attempt)


def clip_ookla_file(source, destination, zoom=CLIP_ZOOM):
    """Keep only the rows whose quadkey starts with a prefix covering the TTA bbox.

    Row group by row group, so a 380 MB global file never sits fully in memory.
    """
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    prefixes = pa.array(bbox_quadkey_prefixes(bbox_lonlat(), zoom))
    parquet = pq.ParquetFile(source)
    parts = []
    for i in range(parquet.num_row_groups):
        keys = parquet.read_row_group(i, columns=["quadkey"]).column("quadkey")
        mask = pc.is_in(pc.utf8_slice_codeunits(keys, 0, zoom), value_set=prefixes)
        if not pc.any(mask).as_py():
            continue
        table = parquet.read_row_group(i)
        parts.append(table.filter(mask))
    table = pa.concat_tables(parts) if parts else parquet.schema_arrow.empty_table()
    tmp = destination.with_suffix(".tmp")
    pq.write_table(table, tmp)
    tmp.replace(destination)
    return table.num_rows


def _read_token():
    token = os.environ.get("OPENCELLID_TOKEN")
    env_file = Path(".env")
    if not token and env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith("OPENCELLID_TOKEN="):
                token = line.split("=", 1)[1].strip().strip('"').strip("'")
    return token


def _opencellid_file():
    """Per-country file, or the worldwide base if that is what was downloaded."""
    for name in (f"{OCID_MCC}.csv.gz", "cell_towers.csv.gz", "cell_towers.csv"):
        path = RAW / "opencellid" / name
        if path.exists():
            return path
    return None


def download_opencellid():
    existing = _opencellid_file()
    if existing is not None:
        print(f"[opencellid] already there: {existing}")
        return existing
    destination = RAW / "opencellid" / f"{OCID_MCC}.csv.gz"
    token = _read_token()
    if not token:
        print("[opencellid] OPENCELLID_TOKEN missing (.env): skipped. "
              "Cells will be reported as missing.")
        return None
    url = ("https://opencellid.org/ocid/downloads?"
           f"token={token}&type=mcc&file={OCID_MCC}.csv.gz")
    _http_download(url, destination)
    with open(destination, "rb") as handle:
        magic = handle.read(2)
    if magic != b"\x1f\x8b":  # not gzip: the server sent an error message
        message = destination.read_text(errors="replace")[:200]
        destination.unlink()
        raise RuntimeError(f"OpenCellID did not return a gzip file: {message!r}")
    return destination


def download():
    """Idempotent: download and clip every missing Ookla quarter, then OpenCellID."""
    INTERIM.mkdir(parents=True, exist_ok=True)
    for kind in KINDS:
        for year, quarter in QUARTERS:
            region = region_path(kind, year, quarter)
            if region.exists():
                print(f"[ookla] {kind} {year} Q{quarter}: already clipped")
                continue
            month = {1: 1, 2: 4, 3: 7, 4: 10}[quarter]
            raw = RAW / "ookla" / f"{year}-{month:02d}-01_{kind}.parquet"
            downloaded_here = not raw.exists()
            if downloaded_here:
                print(f"[ookla] {kind} {year} Q{quarter}: downloading")
                _http_download(ookla_url(kind, year, quarter), raw)
            rows = clip_ookla_file(raw, region)
            print(f"[ookla] {kind} {year} Q{quarter}: {rows} rows kept")
            if downloaded_here:
                raw.unlink()  # the global file is not needed any more
    download_opencellid()


# --------------------------------------------------------------------------
# Ookla: tiles -> communes -> pooled statistics
# --------------------------------------------------------------------------
def read_region(kind, year, quarter):
    path = region_path(kind, year, quarter)
    if not path.exists():
        return None
    df = pd.read_parquet(path)
    df.columns = [str(c) for c in df.columns]
    if "tile" not in df.columns and "geometry" in df.columns:
        from shapely import wkb

        df["tile"] = [wkb.loads(g).wkt if g is not None else None for g in df["geometry"]]
    need = ["quadkey", "tile", "avg_d_kbps", "avg_u_kbps", "avg_lat_ms", "tests", "devices"]
    missing = [c for c in need if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name}: missing columns {missing}; has {list(df.columns)}")
    out = pd.DataFrame({
        "quadkey": df["quadkey"].astype(str),
        "tile_wkt": df["tile"],
        "dl_mbps": df["avg_d_kbps"].astype(float) / 1000.0,
        "ul_mbps": df["avg_u_kbps"].astype(float) / 1000.0,
        "lat_ms": df["avg_lat_ms"].astype(float),
        "tests": df["tests"].astype(float),
        "devices": df["devices"].astype(float),
    })
    out["year"] = year
    out["quarter"] = quarter
    out["kind"] = kind
    return out


def _signature():
    parts = []
    for path in (COMMUNES_FILE, POP_GRID):
        stat = path.stat()
        parts.append(f"{path.name}:{stat.st_size}:{stat.st_mtime_ns}")
    return "|".join(parts)


def _tile_population(tiles_wgs84, grid_path):
    """Population of each tile = zonal sum on the calibrated population grid."""
    import rasterio
    from rasterstats import zonal_stats

    with rasterio.open(grid_path) as src:
        crs = src.crs
    geoms = list(tiles_wgs84.to_crs(crs).geometry)
    stats = zonal_stats(geoms, str(grid_path), stats=["sum"], all_touched=False)
    return np.array([s["sum"] if s["sum"] is not None else 0.0 for s in stats], dtype=float)


def build_tile_reference(communes, frames):
    """quadkey -> code_commune (spatial join on the tile centroid) + tile population.

    The result is cached; the cache is dropped when communes_ref.gpkg or the
    population grid change.
    """
    import geopandas as gpd

    cache = INTERIM / "ookla_tile_ref.parquet"
    sig_file = INTERIM / "ookla_tile_ref.sig"
    signature = _signature()
    known = pd.DataFrame(columns=["quadkey", "code_commune", "pop_tile"])
    if cache.exists() and sig_file.exists() and sig_file.read_text() == signature:
        known = pd.read_parquet(cache)

    uniq = (pd.concat([f[["quadkey", "tile_wkt"]] for f in frames], ignore_index=True)
            .drop_duplicates("quadkey"))
    todo = uniq[~uniq["quadkey"].isin(known["quadkey"])]
    if len(todo):
        print(f"[ookla] locating {len(todo)} new tiles (spatial join + population)")
        tiles = gpd.GeoDataFrame(
            todo[["quadkey"]].reset_index(drop=True),
            geometry=gpd.GeoSeries.from_wkt(todo["tile_wkt"].tolist(), crs=CRS_WGS84),
            crs=CRS_WGS84,
        )
        centroids = tiles.to_crs(CRS_METRIC).geometry.centroid
        points = gpd.GeoDataFrame(tiles[["quadkey"]], geometry=centroids,
                                  crs=CRS_METRIC).to_crs(communes.crs)
        joined = gpd.sjoin(points, communes[["code_commune", "geometry"]],
                           how="inner", predicate="within")
        joined = joined.drop_duplicates("quadkey")[["quadkey", "code_commune"]]
        new = tiles[["quadkey"]].merge(joined, on="quadkey", how="left")
        new["pop_tile"] = 0.0
        inside = new["code_commune"].notna().to_numpy()
        if inside.any():
            new.loc[inside, "pop_tile"] = _tile_population(tiles[inside], POP_GRID)
        known = pd.concat([known, new], ignore_index=True)
        known.to_parquet(cache, index=False)
        sig_file.write_text(signature)
    return known.dropna(subset=["code_commune"])


def pool_tiles(tiles, periods):
    """One row per (commune, tile) over the given quarters.

    Speeds are averaged over quarters with the number of tests as weight, so a
    tile measured in several quarters is not counted several times.
    """
    codes = {y * 10 + q for y, q in periods}
    sub = tiles[(tiles["year"] * 10 + tiles["quarter"]).isin(codes) & (tiles["tests"] > 0)].copy()
    if sub.empty:
        return pd.DataFrame(columns=["code_commune", "quadkey", "tests", "devices",
                                     "dl_mbps", "ul_mbps", "lat_ms", "pop_tile"])
    for col in ("dl_mbps", "ul_mbps", "lat_ms"):
        sub[col] = sub[col] * sub["tests"]
    pooled = sub.groupby(["code_commune", "quadkey"], as_index=False).agg(
        tests=("tests", "sum"), devices=("devices", "sum"),
        dl_mbps=("dl_mbps", "sum"), ul_mbps=("ul_mbps", "sum"), lat_ms=("lat_ms", "sum"),
        pop_tile=("pop_tile", "first"))
    for col in ("dl_mbps", "ul_mbps", "lat_ms"):
        pooled[col] = pooled[col] / pooled["tests"]
    return pooled


def summarise(pooled, codes):
    """Per commune: population-weighted median speeds, sample sizes and flag.

    ``pop_tile`` is the weight, so a tile nobody lives in does not move the
    median. Communes without any tile stay NaN with flag ``missing``.
    """
    cols = ["dl_mbps_wmed", "ul_mbps_wmed", "lat_ms_wmed"]
    rows = []
    for code, grp in pooled.groupby("code_commune"):
        weights = grp["pop_tile"].to_numpy(dtype=float)
        rows.append({
            "code_commune": code,
            "dl_mbps_wmed": _wmed(grp["dl_mbps"], weights),
            "ul_mbps_wmed": _wmed(grp["ul_mbps"], weights),
            "lat_ms_wmed": _wmed(grp["lat_ms"], weights),
            "tests": grp["tests"].sum(),
            "devices": grp["devices"].sum(),  # upper bound: summed over tiles and quarters
            "n_tiles": len(grp),
            "pop_measured": grp["pop_tile"].sum(),
        })
    table = pd.DataFrame(rows, columns=["code_commune"] + cols +
                         ["tests", "devices", "n_tiles", "pop_measured"])
    table = table.set_index("code_commune").reindex(codes)
    for col in ("tests", "devices", "n_tiles", "pop_measured"):
        table[col] = table[col].fillna(0.0)  # counts of observations: 0 is true here
    table["flag"] = quality_flag(table["tests"], table["devices"], table["dl_mbps_wmed"])
    return table


def mobile_trend(tiles, codes):
    """Change in median mobile download speed, early 2025 -> mid 2026 (percent).

    Only computed when BOTH periods pass the sample thresholds; NaN otherwise.
    """
    early = summarise(pool_tiles(tiles, TREND_EARLY), codes)
    late = summarise(pool_tiles(tiles, TREND_LATE), codes)
    ok = ((early["flag"] == "observed") & (late["flag"] == "observed")
          & (early["dl_mbps_wmed"] > 0))
    trend = (late["dl_mbps_wmed"] - early["dl_mbps_wmed"]) / early["dl_mbps_wmed"] * 100.0
    return trend.where(ok)


def quarterly_table(tiles, kind, codes):
    frames = []
    for year, quarter in QUARTERS:
        table = summarise(pool_tiles(tiles, [(year, quarter)]), codes).reset_index()
        table.insert(1, "kind", kind)
        table.insert(2, "year", year)
        table.insert(3, "quarter", quarter)
        frames.append(table)
    return pd.concat(frames, ignore_index=True)


# --------------------------------------------------------------------------
# OpenCellID: cells -> sites -> densities and distance to the nearest 4G site
# --------------------------------------------------------------------------

def clean_opencellid(df):
    """Quality filters shared by the raw csv and the tracked GeoParquet.

    Keeps MCC 604, drops rows without coordinates, applies the sample and
    freshness thresholds, then removes duplicated cells.
    """
    df = df.copy()
    df["radio"] = df["radio"].astype("string").str.strip().str.upper()

    if pd.api.types.is_datetime64_any_dtype(df["updated"]):
        epoch = pd.Timestamp(0, tz=df["updated"].dt.tz)
        df["updated"] = (df["updated"] - epoch) // pd.Timedelta(seconds=1)

    for col in ("mcc", "net", "area", "cell", "unit", "lon", "lat", "samples", "updated"):
        df[col] = pd.to_numeric(df[col], errors="coerce")

    n_start = len(df)
    df = df[df["mcc"] == OCID_MCC]
    n_mcc = len(df)
    df = df.dropna(subset=["lon", "lat"])
    df = df[
        (df["samples"] >= OCID_MIN_SAMPLES)
        & (df["updated"] >= OCID_MIN_UPDATED)
    ]
    df = df.drop_duplicates(["mcc", "net", "area", "cell", "unit"])

    print(
        f"[opencellid] {n_start} rows, "
        f"{n_mcc} with MCC {OCID_MCC}, {len(df)} kept"
    )
    return df.reset_index(drop=True)




def read_opencellid(path):
    """Read OpenCellID CSV/CSV.GZ files, with or without a header."""
    chunks = []

    # Detect whether the first row contains column names.
    first_columns = (
        pd.read_csv(path, nrows=0).columns.astype(str).str.strip().tolist()
    )
    has_header = set(OCID_COLUMNS).issubset(set(first_columns))

    if has_header:
        print("[opencellid] CSV header detected")
        reader = pd.read_csv(path, chunksize=500_000)
    else:
        print("[opencellid] headerless CSV detected")
        reader = pd.read_csv(
            path,
            header=None,
            names=OCID_COLUMNS,
            chunksize=500_000,
        )

    for chunk in reader:
        chunk.columns = chunk.columns.astype(str).str.strip()

        missing = set(OCID_COLUMNS) - set(chunk.columns)
        if missing:
            raise ValueError(
                f"OpenCellID: missing columns {sorted(missing)}"
            )

        chunk["mcc"] = pd.to_numeric(chunk["mcc"], errors="coerce")
        chunk = chunk[chunk["mcc"] == OCID_MCC]

        if not chunk.empty:
            chunks.append(chunk[OCID_COLUMNS])

    if not chunks:
        return clean_opencellid(pd.DataFrame(columns=OCID_COLUMNS))

    return clean_opencellid(pd.concat(chunks, ignore_index=True))



def read_opencellid_parquet(path):
    """Read the tracked GeoParquet (plain pandas: the geometry column is not needed)."""
    df = pd.read_parquet(path)
    df = df.drop(columns=[c for c in ("geometry",) if c in df.columns])
    need = ["radio", "mcc", "net", "area", "cell", "unit", "lon", "lat", "samples", "updated"]
    missing = [c for c in need if c not in df.columns]
    if missing:
        raise ValueError(f"{Path(path).name}: missing columns {missing}; has {list(df.columns)}")
    return clean_opencellid(df)


def load_opencellid_cells():
    """Use only the complete raw OpenCellID source."""
    raw = _opencellid_file()

    if raw is None:
        print("[opencellid] complete raw file unavailable")
        return None, None

    cells = read_opencellid(raw)

    return cells, f"raw file {raw.name}"

def group_sites(x, y, radius=SITE_RADIUS_M):
    """Label cells so that cells closer than ``radius`` metres share a site.

    Single linkage: a chain of cells each within ``radius`` of the next ends up
    in one site.
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree

    n = len(x)
    if n == 0:
        return np.array([], dtype=int)
    pairs = cKDTree(np.c_[x, y]).query_pairs(radius, output_type="ndarray")
    if len(pairs) == 0:
        return np.arange(n)
    graph = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n))
    return connected_components(graph, directed=False)[1]


def build_sites(cells):
    """Group cells within 150 m, separately inside each commune."""
    parts = []

    for code, group in cells.groupby("code_commune"):
        group = group.copy()

        group["site"] = group_sites(
            group["x_m"].to_numpy(),
            group["y_m"].to_numpy(),
        )

        sites = group.groupby("site").agg(
            x_m=("x_m", "mean"),
            y_m=("y_m", "mean"),
            is_4g=("radio", lambda r: r.isin(FOUR_G).any()),
            networks=("net", lambda n: frozenset(n.dropna())),
        ).reset_index(drop=True)

        sites["code_commune"] = code
        parts.append(sites)

    if not parts:
        return pd.DataFrame(
            columns=["x_m", "y_m", "is_4g", "networks", "code_commune"]
        )

    return pd.concat(parts, ignore_index=True)


def distance_to_sites(cell_x, cell_y, cell_pop, cell_idx, site_xy, n_communes):
    """Population-weighted distance to the nearest site, per commune index.

    cell_idx is the position of the commune in the reference list (-1 = outside).
    """
    from scipy.spatial import cKDTree

    columns = ["dist_4g_wmean_km"] + [f"pop_far_{k}km" for k in FAR_KM]
    out = pd.DataFrame(np.nan, index=range(n_communes), columns=columns)
    if len(site_xy) == 0:
        return out
    dist_km = cKDTree(site_xy).query(np.c_[cell_x, cell_y])[0] / 1000.0
    frame = pd.DataFrame({"idx": cell_idx, "pop": cell_pop, "d": dist_km})
    frame = frame[(frame["idx"] >= 0) & (frame["pop"] > 0)]
    for idx, grp in frame.groupby("idx"):
        total = grp["pop"].sum()
        out.loc[idx, "dist_4g_wmean_km"] = float(np.average(grp["d"], weights=grp["pop"]))
        for k in FAR_KM:
            out.loc[idx, f"pop_far_{k}km"] = float(grp.loc[grp["d"] > k, "pop"].sum() / total * 100)
    return out


def _grid_cells(communes):
    """Populated grid cells: metric x, y, population and commune position."""
    import rasterio
    from pyproj import Transformer
    from rasterio.features import rasterize

    with rasterio.open(POP_GRID) as src:
        pop = np.nan_to_num(np.ma.filled(src.read(1, masked=True).astype("float64"), 0.0))
        transform, crs = src.transform, src.crs
        shapes = ((geom, i) for i, geom in enumerate(communes.to_crs(crs).geometry))
        owner = rasterize(shapes, out_shape=pop.shape, transform=transform,
                          fill=-1, dtype="int32")
    rows, cols = np.nonzero((pop > 0) & (owner >= 0))
    xs, ys = transform * (cols + 0.5, rows + 0.5)
    mx, my = Transformer.from_crs(crs, CRS_METRIC, always_xy=True).transform(xs, ys)
    return np.asarray(mx), np.asarray(my), pop[rows, cols], owner[rows, cols]


def opencellid_features(communes):
    """Densities (per 1000 inhabitants) and distance to the nearest 4G site."""
    import geopandas as gpd

    codes = communes["code_commune"].tolist()
    pop = communes.set_index("code_commune")["pop_2024"].astype(float)
    empty = pd.DataFrame(index=codes, columns=[
        "sites_per_1000", "sites_4g_per_1000", "share_4g_sites_pct", "n_network_codes_4g",
        "dist_4g_wmean_km", "pop_far_4g_3km_pct", "pop_far_4g_pct", "pop_far_4g_10km_pct"],
        dtype=float)
    empty["flag_opencellid"] = "missing"
    empty["flag_4g_distance"] = "missing"
    qa = pd.DataFrame(0, index=codes, columns=["n_cells", "n_sites", "n_sites_4g"])

    cells, source = load_opencellid_cells()
    if cells is None:
        print("[opencellid] complete raw file  unavailable: every indicator is 'missing'")
        return empty, qa
    print(f"[opencellid] source: {source}")
    pts = gpd.GeoDataFrame(cells, geometry=gpd.points_from_xy(cells["lon"], cells["lat"]),
                           crs=CRS_WGS84).to_crs(communes.crs)
    pts = gpd.sjoin(pts, communes[["code_commune", "geometry"]], how="inner", predicate="within")
    metric = pts.to_crs(CRS_METRIC)
    cells = pd.DataFrame({"x_m": metric.geometry.x.to_numpy(), "y_m": metric.geometry.y.to_numpy(),
                          "code_commune": pts["code_commune"].to_numpy(),
                          "radio": pts["radio"].to_numpy(), "net": pts["net"].to_numpy()})
    print(f"[opencellid] {len(cells)} cells inside the 146 communes")

    if cells.empty:
        return empty, qa

    if len(cells) < 1000:
        print(
            f"[opencellid] WARNING: only {len(cells)} cells "
            "inside the 146 communes. Coverage is limited."
        )

    sites = build_sites(cells)

    n_sites = (
        sites.groupby("code_commune")
        .size()
        .reindex(codes)
        .fillna(0)
    )

    n_4g = (
        sites[sites["is_4g"]]
        .groupby("code_commune")
        .size()
        .reindex(codes)
        .fillna(0)
    )

    nets = (
        sites[sites["is_4g"]]
        .groupby("code_commune")["networks"]
        .apply(lambda groups: len(set().union(*groups)))
        .reindex(codes)
        .fillna(0)
    )

    qa["n_cells"] = (
        cells.groupby("code_commune")
        .size()
        .reindex(codes)
        .fillna(0)
    )

    qa["n_sites"], qa["n_sites_4g"] = n_sites, n_4g

    has_records = n_sites > 0
    out = empty.copy()
    out["sites_per_1000"] = (n_sites / pop * 1000).where(has_records)
    out["sites_4g_per_1000"] = (n_4g / pop * 1000).where(has_records)
    out["share_4g_sites_pct"] = (n_4g / n_sites.replace(0, np.nan) * 100)
    out["n_network_codes_4g"] = nets.where(has_records)
    out["flag_opencellid"] = np.where(has_records, "observed", "missing")

    total_4g = int(sites["is_4g"].sum())
    if total_4g >= max(OCID_MIN_4G_SITES_FOR_DISTANCE, 1):
        gx, gy, gp, gi = _grid_cells(communes)
        four_g = sites[sites["is_4g"]]
        dist = distance_to_sites(gx, gy, gp, gi, four_g[["x_m", "y_m"]].to_numpy(), len(codes))
        dist.index = codes
        out["dist_4g_wmean_km"] = dist["dist_4g_wmean_km"]
        out["pop_far_4g_3km_pct"] = dist["pop_far_3km"]
        out["pop_far_4g_pct"] = dist["pop_far_5km"]
        out["pop_far_4g_10km_pct"] = dist["pop_far_10km"]
        out["flag_4g_distance"] = np.where(dist["dist_4g_wmean_km"].notna(), "observed", "missing")
    else:
        print(f"[opencellid] only {total_4g} 4G sites in the region (< "
              f"{OCID_MIN_4G_SITES_FOR_DISTANCE}): distance indicators left missing")
    return out, qa


# --------------------------------------------------------------------------
# ANRT: national / urban / rural context (hand-entered, checked)
# --------------------------------------------------------------------------
ANRT_COLUMNS = ["indicateur", "annee", "niveau", "population_reference", "valeur_pct", "source"]


def validate_anrt(df):
    """Checks that would have caught a mis-typed value."""
    errors = []
    if list(df.columns[:6]) != ANRT_COLUMNS:
        errors.append(f"columns must start with {ANRT_COLUMNS}")
        return errors
    if len(df) != 24:
        errors.append(f"expected 24 rows, got {len(df)}")
    if df.duplicated(["indicateur", "annee", "niveau"]).any():
        errors.append("duplicated indicator/year/level")
    if not df["valeur_pct"].between(0, 100).all():
        errors.append("value outside 0-100")
    wide = df.pivot_table(index=["indicateur", "annee"], columns="niveau", values="valeur_pct")
    share = (wide["national"] - wide["rural"]) / (wide["urbain"] - wide["rural"])
    bad = share[(share < 0.5) | (share > 0.8)]
    if len(bad):
        errors.append("national value inconsistent with urban/rural (implied urban share "
                      f"outside 0.5-0.8): {bad.round(2).to_dict()}")
    return errors


def export_anrt_context():
    df = pd.read_csv(ANRT_CROSSWALK, encoding="utf-8-sig")
    errors = validate_anrt(df)
    if errors:
        raise ValueError("ANRT crosswalk: " + "; ".join(errors))
    df[ANRT_COLUMNS].to_csv(OUT_ANRT, index=False, encoding="utf-8")
    return df


# --------------------------------------------------------------------------
# Province-level validation (8 points)
# --------------------------------------------------------------------------
def _norm_name(text):
    import re
    import unicodedata

    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", text.lower())


def hcp_province_rates(rates):
    """Internet-use rate by province (dimension == 'province' only).

    M1's file also holds 'mobile_province' and 'ordinateur_province': those are
    other indicators and must not overwrite the internet-use rates.
    """
    rows = rates[rates["dimension"].astype(str) == "province"]
    return {_norm_name(c): float(r) for c, r in zip(rows["category"], rows["rate_pct"])}



def provincial_validation(features, communes):
    """Population-weighted provincial validation against HCP internet use."""
    if "province" not in communes.columns:
        print("[validation] no 'province' column in communes_ref: skipped")
        return None

    base = communes[
        ["code_commune", "province", "pop_2024"]
    ].merge(
        features[
            [
                "code_commune",
                "mobile_dl_mbps_wmed",
                "fixed_presence_pop_pct",
                "mobile_measured_pop_pct",
            ]
        ],
        on="code_commune",
    )

    rows = []
    for province, grp in base.groupby("province"):
        rows.append({
            "province": province,
            "pop_2024": grp["pop_2024"].sum(),
            "mobile_dl_mbps_wmean": _wmean(
                grp["mobile_dl_mbps_wmed"], grp["pop_2024"]
            ),
            "fixed_presence_pop_pct_wmean": _wmean(
                grp["fixed_presence_pop_pct"], grp["pop_2024"]
            ),
            "mobile_measured_pop_pct_wmean": _wmean(
                grp["mobile_measured_pop_pct"], grp["pop_2024"]
            ),
        })

    table = pd.DataFrame(rows)
    table["hcp_internet_use_pct"] = np.nan

    if HCP_RATES.exists():
        lookup = hcp_province_rates(
            pd.read_csv(HCP_RATES, encoding="utf-8-sig")
        )
        table["hcp_internet_use_pct"] = [
            lookup.get(_norm_name(p), np.nan)
            for p in table["province"]
        ]
    else:
        print(
            f"[validation] {HCP_RATES.name} not found (M1): "
            "correlations not computed"
        )

    table.to_csv(OUT_PROVINCE, index=False, encoding="utf-8-sig")

    from scipy.stats import spearmanr
    import matplotlib.pyplot as plt

    metrics = [
        (
            "mobile_dl_mbps_wmean",
            "Mobile download speed (Mbit/s)",
        ),
        (
            "fixed_presence_pop_pct_wmean",
            "Fixed measurement presence (%)",
        ),
    ]

    known = table.dropna(
        subset=["hcp_internet_use_pct"]
    )

    fig, axes = plt.subplots(1, 2, figsize=(15, 7))

    for ax, (col, xlabel) in zip(axes, metrics):
        pair = known[
            [col, "hcp_internet_use_pct", "province"]
        ].dropna()

        ax.scatter(
            pair[col],
            pair["hcp_internet_use_pct"],
            s=65,
        )

        for _, row in pair.iterrows():
            ax.annotate(
                str(row["province"]),
                (row[col], row["hcp_internet_use_pct"]),
                xytext=(5, 5),
                textcoords="offset points",
                fontsize=8,
            )

        if len(pair) >= 4:
            rho, p = spearmanr(
                pair[col],
                pair["hcp_internet_use_pct"],
            )
            ax.set_title(
                f"Spearman rho={rho:.2f}, p={p:.3f}, n={len(pair)}"
            )
            print(
                f"[validation] Spearman {col} vs HCP internet use "
                f"(n={len(pair)} provinces): rho={rho:.2f}, p={p:.3f}"
            )
        else:
            ax.set_title(
                f"Insufficient data (n={len(pair)})"
            )

        ax.set_xlabel(xlabel)
        ax.set_ylabel("HCP internet use (%)")
        ax.grid(True, alpha=0.3)

    fig.suptitle(
        "Connectivity indicators vs HCP internet use — TTA provinces",
        fontsize=13,
    )
    fig.tight_layout()

    OUT_PROVINCE.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(
        OUT_PROVINCE.parent / "fig_connectivity_validation.png",
        dpi=200,
        bbox_inches="tight",
    )
    plt.close(fig)

    print(
        "[validation] chart saved: "
        f"{OUT_PROVINCE.parent / 'fig_connectivity_validation.png'}"
    )

    return table



# --------------------------------------------------------------------------
# Dictionary
# --------------------------------------------------------------------------
_DL = "Mbit/s"
# (column, description, unit, source, denominator, direction, axis)
# axis "A" = index input; "" = context, quality or flag column (never read by
# the index). Only the columns published in connectivity_communes.csv.
DICTIONARY_ROWS = [
    ("mobile_dl_mbps_wmed", "Population-weighted median mobile download speed (Ookla tiles, last 4 quarters)", _DL, "Ookla Open Data", "tiles weighted by population", "-", "A"),
    ("mobile_ul_mbps_wmed", "Population-weighted median mobile upload speed", _DL, "Ookla Open Data", "tiles weighted by population", "-", "A"),
    ("mobile_lat_ms_wmed", "Population-weighted median mobile latency", "ms", "Ookla Open Data", "tiles weighted by population", "+", "A"),
    ("fixed_dl_mbps_wmed", "Population-weighted median fixed download speed. NaN where no fixed test exists (about 10% of communes)", _DL, "Ookla Open Data", "tiles weighted by population", "-", "A"),
    ("fixed_presence_pop_pct", "Share of the population living in a tile with at least one fixed test. Measurement footprint, NOT coverage; context and data quality only", "%", "Ookla + population grid", "commune population", "-", ""),
    ("mobile_measured_pop_pct", "Share of the population living in a tile with at least one mobile test. Measurement footprint, NOT coverage; context and data quality only", "%", "Ookla + population grid", "commune population", "-", ""),
    ("mobile_tests_per_1000", "Mobile tests per 1000 inhabitants over the last 4 quarters (usage and data quality)", "tests / 1000 inh.", "Ookla Open Data", "commune population", "-", "A"),
    ("mobile_dl_trend_pct", "Change of the median mobile download speed, 2025 Q1-Q2 to 2026 Q2-Q3. NaN unless both periods have >= 30 tests and >= 10 devices. Context and dashboard only", "%", "Ookla Open Data", "early-period speed", "-", ""),
    ("flag_mobile_speed", "observed / low_sample (<30 tests or <10 devices) / missing", "category", "Ookla Open Data", "", "", ""),
    ("flag_fixed_speed", "observed / low_sample (<30 tests or <10 devices) / missing", "category", "Ookla Open Data", "", "", ""),
]


def write_dictionary():
    """Append our missing rows to data/dictionary.csv.

    Existing lines are never rewritten (other layers own them): new rows are
    appended as text, in the file's own column order.
    """
    import csv
    import io

    existing = pd.read_csv(DICTIONARY, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    header = list(existing.columns)
    if "column" not in header:
        raise ValueError(f"{DICTIONARY} has no 'column' column: {header}")
    done = set(existing["column"])
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    added = 0
    for name, description, unit, source, denominator, direction, axis in DICTIONARY_ROWS:
        if name in done:
            continue
        values = {"column": name, "layer": "connectivity", "description": description,
                  "unit": unit, "source": source, "denominator": denominator,
                  "direction": direction, "axis": axis}
        writer.writerow([values.get(c, "") for c in header])
        added += 1
    if added:
        text = DICTIONARY.read_text(encoding="utf-8")
        prefix = "" if text.endswith("\n") else "\n"
        with open(DICTIONARY, "a", encoding="utf-8", newline="") as handle:
            handle.write(prefix + buffer.getvalue())
    print(f"[dictionary] {added} rows added")


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def load_reference():
    import geopandas as gpd

    if not COMMUNES_FILE.exists():
        raise FileNotFoundError(f"{COMMUNES_FILE} missing: run `make referential` first")
    gdf = gpd.read_file(COMMUNES_FILE)
    need = {"code_commune", "pop_2024", "geometry"}
    if need - set(gdf.columns):
        raise ValueError(f"communes_ref.gpkg lacks {sorted(need - set(gdf.columns))}")
    gdf["code_commune"] = gdf["code_commune"].astype(str)
    if len(gdf) != 146 or not gdf["code_commune"].is_unique:
        raise ValueError("communes_ref must have 146 unique codes")
    return gdf


def validate_output(df, codes):
    if len(df) != 146 or not df["code_commune"].is_unique or set(df["code_commune"]) != set(codes):
        raise ValueError("connectivity table must have the 146 reference codes, once each")
    for col in FEATURE_COLUMNS:
        if col.endswith("_pct") and col != "mobile_dl_trend_pct":
            bad = df[col].dropna()
            if ((bad < 0) | (bad > 100)).any():
                raise ValueError(f"{col} outside [0, 100]")
        if col.endswith(("_mbps_wmed", "_km", "_per_1000", "_ms_wmed")) and (df[col].dropna() < 0).any():
            raise ValueError(f"{col} has negative values")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--dictionary", action="store_true")
    args = parser.parse_args()
    if args.download:
        download()
        return
    if args.dictionary:
        write_dictionary()
        return

    warnings.filterwarnings("ignore", category=FutureWarning)
    INTERIM.mkdir(parents=True, exist_ok=True)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    communes = load_reference()
    codes = communes["code_commune"].tolist()
    pop = communes.set_index("code_commune")["pop_2024"].astype(float).reindex(codes)

    frames, missing = {k: [] for k in KINDS}, []
    for kind in KINDS:
        for year, quarter in QUARTERS:
            df = read_region(kind, year, quarter)
            if df is None:
                missing.append(f"{kind} {year} Q{quarter}")
            else:
                frames[kind].append(df)
    if missing:
        raise FileNotFoundError("Ookla region files missing: " + ", ".join(missing)
                                + ". Run `python -m src.connectivity --download` (make data).")
    reference = build_tile_reference(communes, [f for k in KINDS for f in frames[k]])

    features = pd.DataFrame(index=codes)
    qa = pd.DataFrame(index=codes)
    quarterly = []
    tiles_by_kind = {}
    for kind in KINDS:
        tiles = (pd.concat(frames[kind], ignore_index=True)
                 .drop(columns="tile_wkt").merge(reference, on="quadkey", how="inner"))
        tiles_by_kind[kind] = tiles
        recent = summarise(pool_tiles(tiles, RECENT), codes)
        features[f"flag_{kind}_speed"] = recent["flag"]
        features[f"{kind}_dl_mbps_wmed"] = recent["dl_mbps_wmed"]
        if kind == "mobile":
            features["mobile_ul_mbps_wmed"] = recent["ul_mbps_wmed"]
            features["mobile_lat_ms_wmed"] = recent["lat_ms_wmed"]
            features["mobile_tests_per_1000"] = recent["tests"] / pop * 1000
        features[f"{'mobile_measured' if kind == 'mobile' else 'fixed_presence'}_pop_pct"] = (
            (recent["pop_measured"] / pop * 100).clip(upper=100))
        for col in ("tests", "devices", "n_tiles"):
            qa[f"{kind}_{col}"] = recent[col]
        quarterly.append(quarterly_table(tiles, kind, codes))
    features["mobile_dl_trend_pct"] = mobile_trend(tiles_by_kind["mobile"], codes)

    features = features.reset_index(names="code_commune")[["code_commune"] + FEATURE_COLUMNS + FLAG_COLUMNS]
    validate_output(features, codes)
    features.to_csv(OUT_COMMUNES, index=False, encoding="utf-8")
    qa.reset_index(names="code_commune").to_csv(OUT_QA, index=False, encoding="utf-8")
    pd.concat(quarterly, ignore_index=True).to_csv(OUT_QUARTERLY, index=False, encoding="utf-8")
    export_anrt_context()
    provincial_validation(features, communes)

    print(f"[connectivity] {OUT_COMMUNES.name}: {features.shape[0]} rows x {features.shape[1]} columns")
    for flag in FLAG_COLUMNS:
        print(f"  {flag}: {features[flag].value_counts().to_dict()}")


if __name__ == "__main__":
    main()
