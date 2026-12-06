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

# --- census (M1) -----------------------------------------------------------
CEE_XLSX_URL = "https://www.hcp.ma/file/242672/"
DOUARS_XLSX_URL = "https://www.hcp.ma/region-tanger/attachment/2814273/"
REGIONAL_NOTE_URL = "https://m.hcp.ma/file/244113"

CENSUS_XLSX = RAW / "hcp" / "hcp_2024.xlsx"  # same file as HCP_XLSX, kept for clarity
CEE_XLSX = RAW / "hcp" / "cee_2023_2024.xlsx"
DOUARS_XLSX = RAW / "hcp" / "douars_tta.xlsx"
REGIONAL_NOTE_PDF = RAW / "hcp" / "note_regionale_2024.pdf"

CENSUS_OUT = PROCESSED / "census_communes.csv"

# --- harmonize: the one table per commune read by the analysis stage --------
COMMUNES_REF = PROCESSED / "communes_ref.gpkg"
LAYER_TABLES = {
    "population": PROCESSED / "population_communes.csv",
    "census": PROCESSED / "census_communes.csv",
    "accessibility": PROCESSED / "accessibility_communes.csv",
    "connectivity": PROCESSED / "connectivity_communes.csv",
}
FEATURES_CSV = PROCESSED / "communes_features.csv"
FEATURES_GPKG = PROCESSED / "communes_features.gpkg"
DICTIONARY = DATA / "dictionary.csv"
DOUARS_OUT = INTERIM / "douars_tta.csv"
INTERNET_RATES = CROSSWALKS / "hcp_internet_rates.csv"
DOUARS_XWALK = CROSSWALKS / "douars_communes.csv"
INTERNET_VALIDATION = PROCESSED / "internet_validation.csv"
ICT_VALIDATION = PROCESSED / "ict_validation.csv"
DOUAR_OVERRIDES = CROSSWALKS / "douar_overrides.csv"

# Provincial legal population, RGPH 2024 (sums to POP_TOTAL_TTA).
PROVINCE_POP = {
    "Tanger-Assilah": 1_494_413,
    "M'diq-Fnideq": 254_064,
    "Tétouan": 611_928,
    "Fahs-Anjra": 100_789,
    "Larache": 510_211,
    "Al Hoceima": 371_527,
    "Chefchaouen": 412_713,
    "Ouezzane": 274_577,
}

# Regional internet-use reference rate, population aged 5+ (HCP note, p. 25).
INTERNET_REGION_PCT = 54.6
INTERNET_REGION_FEMALE_PCT = 52.0
INTERNET_REGION_MALE_PCT = 57.1

# Regional ICT-equipment reference rates, population aged 5+ (HCP note, p. 49-50).
MOBILE_REGION_PCT = 70.2
COMPUTER_REGION_PCT = 6.6

# --- accessibility (OSM roads and services) ---------------------------------
OSM_PBF_URL = "https://download.geofabrik.de/africa/morocco-latest.osm.pbf"
OSM_PBF = RAW / "osm" / "morocco-latest.osm.pbf"

# km/h on a dry day; a *_link takes its parent's speed
ROAD_SPEEDS = {
    "motorway": 100, "motorway_link": 100,
    "trunk": 80, "trunk_link": 80,
    "primary": 60, "primary_link": 60,
    "secondary": 50, "secondary_link": 50,
    "tertiary": 40, "tertiary_link": 40,
    "unclassified": 30, "residential": 30,
    "living_street": 10, "service": 15,
    "track": 15,
}
# winter scenario: snow and mud on unpaved and mountain roads
WINTER_TRACK_KMH = 5
WINTER_MOUNTAIN_UNCLASSIFIED_KMH = 20
MOUNTAIN_ELEV_M = 800

WALK_KMH = 4.0          # walking speed on flat ground, before Tobler's slope penalty
WALK_MIN_KMH = 1.0      # floor so a noisy 30 m slope cannot give an absurd walk
TT_LIMIT_MIN = 90       # pairs kept in the optimisation travel matrix
CITY_MIN_POP = 50_000   # "city" = municipality of at least this population
POI_MERGE_M = 50        # points of the same class closer than this are one site

# classes that count as "a public service" for pop_over_30min_any_public_pct
PUBLIC_CLASSES = ("admin", "post", "health", "school_any", "youth_community", "library")
# existing public buildings that could host a centre (optimisation candidates)
CANDIDATE_CLASSES = ("admin", "post", "youth_community", "library", "school_any")

# --- misc ------------------------------------------------------------------
RANDOM_SEED = 42

# --- optimisation (MCLP / LSCP) --------------------------------------------
DEMAND_POINTS = PROCESSED / "demand_points.gpkg"
CANDIDATE_SITES = PROCESSED / "candidate_sites.gpkg"
TRAVEL_MATRIX = PROCESSED / "travel_matrix.parquet"
IVNC_RESULTS = PROCESSED / "ivnc_results.csv"  # written by src.index
OPT_RESULTS = PROCESSED / "optimization_results.parquet"
CENTRES_SELECTED = PROCESSED / "centres_selected.csv"
LSCP_RESULTS = PROCESSED / "lscp_results.csv"

OPT_T = (15, 30, 45, 60)
OPT_T_MAIN = 15
OPT_N_MAX = 30
OPT_SEED = 42
OPT_TIME_LIMIT = 120
OPT_NO_REGRET_SHARE = 0.5
RANDOM_BASELINE_DRAWS = 1000

# --- p-median comparison (optimisation robustness) --------------------------
# Second objective: minimise average travel time. Additive, never touches the
# MCLP grid. Decisions locked in docs/plan_optimisation.md §12.
PMEDIAN_OUT = PROCESSED / "pmedian_results.csv"
PMEDIAN_UNREACHABLE_MIN = 120.0  # demand with no candidate within 90 min, stated
PMEDIAN_TIME_LIMIT = 300         # seconds per solve (HiGHS)
PMEDIAN_N = (10, 20)

# Main demand weighting: vulnerable people, not people. Falls back to
# population when ivnc_results.csv is absent; population stays in the grid as
# the sensitivity variant.
OPT_MAIN_WEIGHTING = "ivnc"
# --- supplements: HCP files sent by the Datathon organizers (Nov 2026) ------
# Received by e-mail, not downloadable: put them in data/raw/datathon-data/.
# The demographic, CEE and douar workbooks duplicate the hcp.ma files above.
DATATHON_DIR = RAW / "datathon-data"
POVERTY_GLOB = "la_base_de_donnees_de_la_cartographie_de_la_pauvrete*.xls"
URBAN_HOUSING_GLOB = "indicateurs_communaux_du_parc_logement_urbain*.xlsx"
DOUARS_DATATHON_GLOB = "population_et_menages_par_douar*.xlsx"
# STRICTLY CONFIDENTIAL (Datathon use only): never commit, publish or plot the points
XY_DOUARS_GLOB = "XY_Douars*.xlsx"

SUPPLEMENTS_OUT = PROCESSED / "supplements_communes.csv"
LAYER_TABLES["supplements"] = SUPPLEMENTS_OUT
ICT_POVERTY_VALIDATION = PROCESSED / "ict_poverty_validation.csv"
ICT_POVERTY_FIG = PROCESSED / "fig_ict_poverty_validation.png"
XY_VALIDATION_DOUARS = INTERIM / "xy_validation_douars.csv"  # git-ignored
XY_VALIDATION_SUMMARY = PROCESSED / "xy_validation_summary.csv"  # aggregates only
# douar-based features: coverage below this share of the population -> low_sample
LOW_SAMPLE_COVERAGE = 90.0
# ------------------------------------------------------------------
# IVNC - Indicateurs utilisés pour construire l'indice
# ------------------------------------------------------------------

INDEX_SEED = 42
MC_DRAWS = 10_000
IVNC_OUT = PROCESSED / "ivnc_results.csv"
# 0-1 score and weight of each of the 21 indicators, per commune (python -m src.index --indicators-only)
IVNC_INDICATORS_OUT = PROCESSED / "ivnc_indicators.csv"

INDEX_INDICATORS = {
    "A": [
        {"column": "mobile_dl_mbps_wmed", "transform": None},
        {"column": "mobile_lat_ms_wmed", "transform": "log1p"},
        {"column": "fixed_dl_mbps_wmed", "transform": None},
        {"column": "mobile_tests_per_1000", "transform": "log1p"},
        {"column": "internet_cafe_per_10k", "transform": "log1p"},
    ],
    "B": [
        {"column": "illiteracy_10p_f_pct", "transform": None},
        {"column": "primary_or_less_pct", "transform": None},
        {"column": "reads_french_pct", "transform": None},
        {"column": "pop_60p_pct", "transform": None},
    ],
    "C": [
        {"column": "unemployment_pct", "transform": None},
        {"column": "activity_f_pct", "transform": None},
        {"column": "no_running_water_pct", "transform": None},
        {"column": "wood_fuel_pct", "transform": "log1p"},
        {"column": "establishments_per_1000", "transform": None},
        {"column": "rural_smod_pop_pct", "transform": None},
    ],
    "D": [
        {"column": "tt_admin_min_wmean", "transform": None},
        {"column": "tt_health_min_wmean", "transform": None},
        {"column": "pop_over_30min_any_public_pct", "transform": "log1p"},
        {"column": "slope_wmean_deg", "transform": None},
        {"column": "dist_paved_road_km", "transform": None},
        {"column": "dispersed_douar_pop_pct", "transform": None},
    ],
}

INDEX_RURAL_ONLY = [
    "dist_paved_road_km",
    "dispersed_douar_pop_pct",
]

INDEX_LOW_SAMPLE_FLAGS = {
    "mobile_dl_mbps_wmed": "flag_mobile_speed",
    "mobile_lat_ms_wmed": "flag_mobile_speed",
    "fixed_dl_mbps_wmed": "flag_fixed_speed",
    "dispersed_douar_pop_pct": "flag_dispersed_douar_pop_pct",
}

# --- cartography: the shared map standard (src/maps.py) ---------------------
# Every module draws its maps through src/maps.py so the report, the notebook
# and the dashboard look the same. Interface frozen in docs/plan_cartography.md.
MAP_DPI = 200
MAP_CLASSES = 5
MAP_SCALE_KM = 20
MAP_FIGSIZE = (9, 7)
MISSING_COLOR = "#d9d9d9"
# sequential orange, spec §15: light = less vulnerable, dark = most vulnerable
VULN_PALETTE = ["#FDF1DE", "#F6C89A", "#E8935C", "#C25A2C", "#7E2A10"]
LISA_COLORS = {
    "HH": "#d7191c",
    "LL": "#2c7bb6",
    "HL": "#fdae61",
    "LH": "#abd9e9",
    "ns": "#eeeeee",
}
LISA_ORDER = ["HH", "LL", "HL", "LH", "ns"]
SOURCE_LINE = "Source : HCP RGPH 2024, Ookla, OSM — calculs FractureNum"

# --- analysis: typology and hotspots ----------------------------------------
# Read from IVNC_OUT (defined in the index block above, written by src.index).

TYPOLOGY_OUT = PROCESSED / "typology.csv"
TYPOLOGY_PROFILES_OUT = PROCESSED / "typology_profiles.csv"
TYPOLOGY_K = 4                    # chosen after the scan in notebook 04
TYPOLOGY_K_RANGE = (3, 7)         # inclusive bounds of the k scan
CLUSTER_SEED = 42
CLUSTER_BOOTSTRAP = 500
TRANSITIONAL_THRESHOLD = 0.7      # a commune below this stability is transitional
MIN_TYPE_SIZE = 8                 # a smaller type is not a policy group

HOTSPOTS_OUT = PROCESSED / "hotspots.csv"
HOTSPOTS_GLOBAL_OUT = PROCESSED / "hotspots_global.csv"
SPATIAL_SEED = 42
# 9 999, not 999: with 999 permutations the smallest reachable p-value is
# 1/(999+1) = 0.001, while the Benjamini-Hochberg threshold can fall to
# alpha/146 = 0.00034. Below that floor no commune can ever be significant,
# whatever the signal. 9 999 puts the floor at 0.0001, safely below.
SPATIAL_PERMUTATIONS = 9_999
LISA_ALPHA = 0.05

# --- website export (src/export_web.py, docs/plan_website.md §3) ------------
WEB_DATA = ROOT / "web" / "public" / "data"
WEB_SIMPLIFY_M = 100              # boundary simplification tolerance, metres
WEB_BUDGET_GZIP_BYTES = 3_000_000  # all exported files together, gzipped
# Opening cost of a centre: real Moroccan projects, one row each (src/costs.py)
CENTRE_COSTS = DATA / "centre_costs.csv"
