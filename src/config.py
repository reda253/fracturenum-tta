"""Shared constants for the FractureNum TTA pipeline.

Keep this file additive: each layer appends its own block at the bottom instead
of editing someone else's.
"""
from pathlib import Path

# --- paths -----------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"
CROSSWALKS = DATA / "crosswalks"

# --- reference systems -----------------------------------------------------
CRS_WGS84 = "EPSG:4326"
CRS_METRIC = "EPSG:32630"  # UTM 30N; the OSM commune layer is already in this CRS

# --- region ----------------------------------------------------------------
N_COMMUNES = 146
POP_TOTAL_TTA = 4_030_222
AREA_TTA_KM2 = 16_157
# (lon_min, lat_min, lon_max, lat_max): the 146 communes buffered by ~10 km
TTA_BBOX = (-6.39, 34.39, -3.69, 36.04)

# --- population grid (WorldPop R2025A, 2024, constrained) ------------------
WORLDPOP_URL = (
    "https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2024/"
    "MAR/v1/100m/constrained/mar_pop_2024_CN_100m_R2025A_v1.tif"
)
WORLDPOP_FILE = RAW / "worldpop" / "mar_pop_2024_CN_100m_R2025A_v1.tif"
WORLDPOP_NODATA = -99999.0
WORLDPOP_RES_DEG = 0.00083333333  # 3 arc-seconds

# --- terrain (Copernicus DEM GLO-30) ---------------------------------------
DEM_DIR = RAW / "dem"
DEM_RES_M = 30
DEM_NODATA_THRESHOLD = -1000.0  # GLO-30 declares no nodata; voids are ~ -32767
DEM_URL_TEMPLATE = "https://copernicus-dem-30m.s3.amazonaws.com/{tile}/{tile}.tif"
DEM_TILES = [
    f"Copernicus_DSM_COG_10_N{lat}_00_W{lon}_00_DEM"
    for lat in ("34", "35")
    for lon in ("004", "005", "006", "007")
]

# --- census ----------------------------------------------------------------
POP_XLSX_URL = "https://www.hcp.ma/file/242671/"

# --- referential (HCP RGPH 2024 workbook + OSM boundaries) ------------------
HCP_XLSX = RAW / "hcp" / "hcp_2024.xlsx"
OSM_COMMUNES = INTERIM / "osm_communes_tta.gpkg"
CROSSWALK_COMMUNES = CROSSWALKS / "osm_hcp_communes.csv"

# --- degree of urbanisation (GHSL SMOD, 30 arc-second, EPSG:4326) ----------
SMOD_DIR = RAW / "ghsl"
_SMOD_STEM = "GHS_SMOD_E2025_GLOBE_R2023A_4326_30ss_V2_0"
SMOD_ZIP = SMOD_DIR / f"{_SMOD_STEM}.zip"
SMOD_TIF = SMOD_DIR / f"{_SMOD_STEM}.tif"
SMOD_URL = (
    "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_SMOD_GLOBE_R2023A/"
    "GHS_SMOD_E2025_GLOBE_R2023A_4326_30ss/V2-0/"
    f"{_SMOD_STEM}.zip"
)

# --- misc ------------------------------------------------------------------
RANDOM_SEED = 42
