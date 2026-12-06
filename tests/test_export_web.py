"""Checks for the website export (docs/plan_website.md §8)."""
import gzip
import inspect
import json

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from src import config, export_web

FILES = (
    "communes.geojson", "communes.json", "types.json", "simulator.json",
    "sites.geojson", "reach.json", "demand.geojson", "lscp.json", "kpis.json",
    "validation.json", "pmedian.json", "costs.json",
)
INPUTS = (config.IVNC_OUT, config.TYPOLOGY_OUT, config.HOTSPOTS_OUT, config.FEATURES_GPKG,
          config.OPT_RESULTS, config.TRAVEL_MATRIX, config.DEMAND_POINTS, config.CANDIDATE_SITES)
needs_inputs = pytest.mark.skipif(
    not all(p.exists() for p in INPUTS), reason="run `make features analysis` first"
)


# --- unit -------------------------------------------------------------------
def test_round_pop_to_the_nearest_hundred():
    assert export_web.round_pop(2_762_636.4) == 2_762_600
    assert export_web.round_pop(2_484_031.0) == 2_484_000
    assert export_web.round_pop(float("nan")) is None


def test_simplify_coverage_keeps_neighbours_glued():
    left = box(0, 0, 1000, 1000)
    right = box(1000, 0, 2000, 1000)
    gdf = gpd.GeoDataFrame({"code_commune": ["a", "b"]}, geometry=[left, right], crs=config.CRS_METRIC)
    out = export_web.simplify_coverage(gdf, 50).set_index("code_commune")
    assert set(out.index) == {"a", "b"}
    assert out.geometry.union_all().area == pytest.approx(2_000_000, rel=1e-6)
    assert out.loc["a"].geometry.intersection(out.loc["b"].geometry).area == pytest.approx(0)


def test_reach_payload_buckets_follow_the_minutes_rule():
    matrix = pd.DataFrame({
        "demand_id": ["D0", "D1", "D2", "D3"],
        "site_id": ["S1"] * 4,
        "minutes": [15.0, 15.01, 60.0, 61.0],
    })
    out = export_web.reach_payload(matrix, ["D0", "D1", "D2", "D3"], ["S1", "S2"])
    assert out["sites"]["S1"] == {"d": [0, 1, 2], "t": [0, 1, 3]}
    assert out["sites"]["S2"] == {"d": [], "t": []}


def test_module_never_touches_confidential_paths():
    source = inspect.getsource(export_web)
    assert "datathon-data" not in source
    assert "xy_" not in source.lower()
    assert "XY_VALIDATION" not in source


# --- outputs ----------------------------------------------------------------
@pytest.fixture(scope="module")
def exported(tmp_path_factory):
    if not all(p.exists() for p in INPUTS):
        pytest.skip("run `make features analysis` first")
    out = tmp_path_factory.mktemp("web")
    sizes = export_web.main(out)
    data = {name: json.loads((out / name).read_text(encoding="utf-8")) for name in FILES}
    return out, sizes, data


@needs_inputs
def test_every_file_is_written_and_stamped(exported):
    _, _, data = exported
    for name in FILES:
        assert data[name]["generated_at"]
        assert data[name]["source_commit"]


@needs_inputs
def test_communes_match_the_geometry(exported):
    _, _, data = exported
    communes = data["communes.json"]["communes"]
    codes = [c["code"] for c in communes]
    assert len(codes) == config.N_COMMUNES == len(set(codes))
    geo_codes = {f["properties"]["code"] for f in data["communes.geojson"]["features"]}
    assert geo_codes == set(codes)
    assert {c["zone"] for c in communes} <= {"vulnerable", "favorisee", "aucune"}
    assert all(c["pop"] % 100 == 0 for c in communes)
    assert all(1 <= c["ivnc_class"] <= 5 for c in communes)


@needs_inputs
def test_every_simulator_site_is_exported(exported):
    _, _, data = exported
    sim = data["simulator.json"]
    ids = set(export_web.used_site_ids(sim))
    site_ids = {f["properties"]["site_id"] for f in data["sites.geojson"]["features"]}
    # the p-median networks share the candidate set but not necessarily the
    # buildings: their sites must be exported too, or the toggle is blank
    pmedian_ids = set()
    if "pmedian.json" in data:
        pmedian_ids = {
            s for row in data["pmedian.json"]["rows"] for s in row["site_ids"]
        }
    assert ids | pmedian_ids == site_ids
    assert ids | pmedian_ids <= set(data["reach.json"]["sites"])
    n_demand = len(data["demand.geojson"]["features"])
    for entry in data["reach.json"]["sites"].values():
        assert all(0 <= i < n_demand for i in entry["d"])


@needs_inputs
def test_simulator_spot_check_matches_the_report(exported):
    _, _, data = exported
    s = data["simulator.json"]["scenarios"]["restricted"]["15"]["ivnc"]
    i = 10 - 1
    assert s["mclp"]["coverage_pct_pop"][i] == pytest.approx(72.0, abs=0.05)
    best_naive = max(s[k]["covered_pop"][i] for k in ("capitals", "largest_towns", "random"))
    assert s["mclp"]["covered_pop"][i] - best_naive == 278_600
    assert len(s["mclp"]["site_ids"][i]) == 10


@needs_inputs
def test_export_is_within_budget(exported):
    _, sizes, _ = exported
    assert sum(sizes.values()) < config.WEB_BUDGET_GZIP_BYTES


@needs_inputs
def test_no_output_carries_douar_data(exported):
    out, _, _ = exported
    for name in FILES:
        text = (out / name).read_text(encoding="utf-8")
        for token in ("X_WGS84", "Y_WGS84", "douar_code", "code_douar"):
            assert token not in text, f"{name} contains {token}"


@needs_inputs
def test_committed_export_is_current_shape():
    """web/public/data is committed: it must parse and hold 146 communes."""
    path = config.WEB_DATA / "communes.json"
    if not path.exists():
        pytest.skip("run `make web-data`")
    communes = json.loads(path.read_text(encoding="utf-8"))["communes"]
    assert len(communes) == config.N_COMMUNES
    assert len(gzip.compress(path.read_bytes())) < 300_000


@needs_inputs
def test_every_commune_explains_its_score_with_21_indicators(exported):
    """« Pourquoi ce score ? »: 21 indicators per commune, the weighted mean of
    each axis gives back the published axis score."""
    _, _, data = exported
    if not config.IVNC_INDICATORS_OUT.exists():
        pytest.skip("run `python -m src.index --indicators-only`")
    for c in data["communes.json"]["communes"]:
        b = c["breakdown"]
        assert sum(len(v) for v in b.values()) == 21
        for axis, items in b.items():
            scored = [i for i in items if i["score"] is not None and i["weight"] > 0]
            assert scored, (c["name"], axis)
            assert all(0 <= i["score"] <= 100 and 1 <= i["rank"] <= config.N_COMMUNES for i in scored)
            mean = sum(i["score"] * i["weight"] for i in scored) / sum(i["weight"] for i in scored)
            assert abs(mean - c["axes"][axis] * 100) < 1.0, (c["name"], axis)   # scores rounded to integers
