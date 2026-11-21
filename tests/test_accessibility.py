import geopandas as gpd
import numpy as np
import pandas as pd
import pytest

from src import config
from src.accessibility import (
    CANDIDATES,
    DEMAND,
    MATRIX,
    OUT_CSV,
    SERVICES,
    _name_score,
    classify_pois,
    dedupe_pois,
    own_seat_times,
    walk_kmh,
)
from scipy.sparse import csr_matrix

REF = config.PROCESSED / "communes_ref.gpkg"
CENSUS = config.PROCESSED / "census_communes.csv"

needs_output = pytest.mark.skipif(
    not (OUT_CSV.exists() and SERVICES.exists()), reason="run `python -m src.accessibility` first"
)
needs_optimisation = pytest.mark.skipif(
    not (CANDIDATES.exists() and DEMAND.exists() and MATRIX.exists()),
    reason="run `python -m src.accessibility` first",
)


@pytest.fixture(scope="module")
def table():
    return pd.read_csv(OUT_CSV, dtype={"code_commune": str})


@pytest.fixture(scope="module")
def ref():
    return gpd.read_file(REF)


# --- unit tests (no data needed) -------------------------------------------

def _pois(rows):
    columns = ["name", "amenity", "office", "healthcare", "name_fr", "name_ar", "x"]
    df = pd.DataFrame(rows, columns=columns)
    return gpd.GeoDataFrame(
        df.drop(columns="x"),
        geometry=gpd.points_from_xy(df["x"], np.full(len(df), 35.5)),
        crs=config.CRS_WGS84,
    )


def test_classification_uses_tags_and_names():
    pois = _pois(
        [
            ["Commune Bni Ahmed", None, None, None, None, None, -5.00],
            ["Café de la Commune", "cafe", None, None, None, None, -5.01],
            ["Lycée Ibn Khaldoun", "school", None, None, None, None, -5.02],
            ["École Al Amal", "school", None, None, None, "مدرسة", -5.03],
            ["مستوصف", None, None, None, None, None, -5.04],
            ["Pharmacie", "pharmacy", None, "pharmacy", None, None, -5.05],
            ["Dar Chabab", None, None, None, None, None, -5.06],
            ["Barid Al-Maghrib", "post_office", None, None, None, None, -5.07],
        ]
    )
    classes = classify_pois(pois).groupby("name")["class"].apply(set)
    assert classes["Commune Bni Ahmed"] == {"admin"}
    assert "Café de la Commune" not in classes  # commercial: never an administration
    assert classes["Lycée Ibn Khaldoun"] == {"school_secondary", "school_any"}
    assert classes["École Al Amal"] == {"school_any"}
    assert classes["مستوصف"] == {"health"}
    assert "Pharmacie" not in classes
    assert classes["Dar Chabab"] == {"youth_community"}
    assert classes["Barid Al-Maghrib"] == {"post"}


def test_dedupe_merges_close_points_of_the_same_class_only():
    points = gpd.GeoDataFrame(
        {"class": ["post", "post", "post", "admin"]},
        geometry=gpd.points_from_xy([0, 30, 500, 10], [0, 0, 0, 0]),
        crs=config.CRS_METRIC,
    )
    out = dedupe_pois(points)
    assert (out["class"] == "post").sum() == 2
    assert (out["class"] == "admin").sum() == 1


def test_walking_speed_is_slower_on_slopes():
    v = walk_kmh(np.array([0.0, 10.0, 30.0, 80.0, np.nan]))
    assert v[0] == config.WALK_KMH
    assert v[0] > v[1] > v[2] >= config.WALK_MIN_KMH
    assert v[3] == config.WALK_MIN_KMH
    assert v[4] == config.WALK_KMH  # no slope -> flat


def test_seat_name_score():
    assert _name_score("sebtazzinate", "azzinate") == 100  # market-day prefix dropped
    assert _name_score("tlatarissana", "tlatarissana") == 100
    assert _name_score("bniahmedcharqia", "had") < 85  # a short hamlet name cannot match
    assert _name_score("", "x") == 0


def test_own_seat_ignores_a_closer_neighbouring_seat():
    # line graph 0 - 1 - 2 - 3, 10 min per edge; commune 0 = nodes {0, 1}, commune 1 = {2, 3}
    i, j = np.array([0, 1, 2]), np.array([1, 2, 3])
    graph = csr_matrix((np.full(3, 10.0), (i, j)), shape=(4, 4))
    seats = {0: np.array([0]), 1: np.array([3])}
    cell_node = np.array([1, 2])  # cell of commune 0 sits on node 1, next to commune 1's land
    t = own_seat_times(graph, seats, cell_node, np.array([0, 1]), 2)
    assert t.tolist() == [10.0, 10.0]
    seats_far = {0: np.array([0]), 1: np.array([0])}  # commune 1 must drive back to node 0
    assert own_seat_times(graph, seats_far, cell_node, np.array([0, 1]), 2).tolist() == [10.0, 20.0]


# --- layer output ---------------------------------------------------------

@needs_output
def test_one_row_per_reference_commune(table, ref):
    assert len(table) == config.N_COMMUNES
    assert table["code_commune"].is_unique
    assert set(table["code_commune"]) == set(ref["code_commune"].astype(str))


@needs_output
def test_times_are_non_negative_and_winter_is_slower(table):
    times = [c for c in table.columns if c.startswith("tt_")]
    assert (table[times] >= 0).all().all()
    assert (table["tt_admin_min_wmean_winter"] >= table["tt_admin_min_wmean"] - 1e-6).all()


@needs_output
def test_percentages_in_range(table):
    for column in [c for c in table.columns if c.endswith("_pct")]:
        s = table[column].dropna()
        assert s.between(0, 100).all(), column


@needs_output
def test_tanger_is_better_connected_than_the_median_commune(table, ref):
    tanger = ref.loc[ref["name_fr"].eq("Tanger"), "code_commune"].astype(str).iloc[0]
    value = table.set_index("code_commune").at[tanger, "tt_admin_min_wmean"]
    assert value < table["tt_admin_min_wmean"].median()


@needs_output
def test_every_commune_has_a_located_seat(table):
    allowed = {"observed", "estimated_place", "estimated_cluster"}
    assert set(table["flag_tt_admin"]) <= allowed
    assert table["tt_admin_min_wmean"].notna().all()


@needs_output
def test_every_public_class_has_a_service():
    services = gpd.read_file(SERVICES)
    for cls in config.PUBLIC_CLASSES:
        assert (services["class"] == cls).any(), cls


@needs_output
def test_every_column_is_in_the_dictionary(table):
    documented = set(pd.read_csv(config.DATA / "dictionary.csv")["column"])
    assert set(table.columns) - {"code_commune"} <= documented


@needs_output
@pytest.mark.skipif(not CENSUS.exists(), reason="M1's census_communes.csv not built yet")
def test_admin_time_agrees_with_census_distance_to_paved_road(table):
    census = pd.read_csv(CENSUS, dtype={"code_commune": str})
    if "dist_paved_road_km" not in census:
        pytest.skip("dist_paved_road_km not in census_communes.csv yet")
    merged = table.merge(census[["code_commune", "dist_paved_road_km"]], on="code_commune")
    rho = merged["tt_admin_min_wmean"].corr(merged["dist_paved_road_km"], method="spearman")
    assert rho > 0


# --- optimisation inputs ----------------------------------------------------

@needs_optimisation
def test_travel_matrix_is_consistent():
    sites = gpd.read_file(CANDIDATES)
    demand = gpd.read_file(DEMAND)
    matrix = pd.read_parquet(MATRIX)
    assert sites["site_id"].is_unique and demand["demand_id"].is_unique
    assert matrix["minutes"].between(0, config.TT_LIMIT_MIN).all()
    assert set(matrix["site_id"]) <= set(sites["site_id"])
    assert set(matrix["demand_id"]) <= set(demand["demand_id"])
    assert not matrix.duplicated(["demand_id", "site_id"]).any()
