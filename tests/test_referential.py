import geopandas as gpd
import pandas as pd
import pytest

from src import config
from src.referential import build_reference, check_reference, read_hcp_communes
from src.utils import load_communes

REF = config.PROCESSED / "communes_ref.gpkg"
needs_ref = pytest.mark.skipif(not REF.exists(), reason="run `make referential` first")
needs_xlsx = pytest.mark.skipif(not config.HCP_XLSX.exists(), reason="run `make referential` first")


@pytest.fixture(scope="module")
def ref():
    return gpd.read_file(REF)


@needs_ref
def test_one_row_per_commune(ref):
    assert len(ref) == config.N_COMMUNES
    assert ref["code_commune"].is_unique
    assert not ref["code_commune"].isna().any()


@needs_ref
def test_codes_are_text(ref):
    assert ref["code_commune"].map(type).eq(str).all()


@needs_ref
def test_population_total_is_exact(ref):
    assert int(ref["pop_2024"].sum()) == config.POP_TOTAL_TTA


@needs_ref
def test_area_and_overlap(ref):
    total = float(ref["area_km2"].sum())
    assert abs(total - config.AREA_TTA_KM2) < 0.01 * config.AREA_TTA_KM2
    assert total - ref.geometry.union_all().area / 1e6 < 0.001 * total


@needs_ref
def test_geometry_is_valid_and_projected(ref):
    assert ref.crs.to_string() == config.CRS_METRIC
    assert ref.geometry.is_valid.all()
    assert not ref.geometry.is_empty.any()


@needs_ref
def test_every_polygon_used_once(ref):
    assert ref["name_osm"].is_unique
    osm = gpd.read_file(config.OSM_COMMUNES)
    assert set(ref["name_osm"]) == set(osm["name_fr"])


@needs_ref
def test_matching_is_crosswalk_plus_auto(ref):
    assert (ref["match_method"] == "manual").sum() == 6
    auto = ref.loc[ref["match_method"] == "auto", "match_score"]
    assert (auto >= 85).all()
    assert set(ref["match_method"]) == {"auto", "manual"}


@needs_ref
def test_urban_flag_is_consistent(ref):
    assert ref["pop_urban_pct"].between(0, 100).all()
    assert (ref["is_urban"] == (ref["pop_urban_pct"] >= 50)).all()
    assert ref.loc[ref["name_fr"] == "Tanger", "pop_2024"].iloc[0] == 1_275_428


@needs_ref
def test_acceptance_checks_pass(ref):
    assert check_reference(ref, verbose=False) == {}


@needs_ref
def test_utils_loader_now_returns_codes():
    gdf = load_communes()
    assert len(gdf) == config.N_COMMUNES
    assert gdf["code_commune"].map(type).eq(str).all()


@needs_xlsx
def test_hcp_extraction():
    df = read_hcp_communes()
    assert len(df) == config.N_COMMUNES
    assert int(df["pop_2024"].sum()) == config.POP_TOTAL_TTA
    # Tanger once, never one of its four arrondissements
    assert (df["name_hcp"] == "Tanger").sum() == 1
    assert not df["name_hcp"].str.startswith("Arrondissement").any()
    assert df["province"].nunique() == 8
    assert (df["pop_urban"] + df["pop_rural"] == df["pop_2024"]).all()
