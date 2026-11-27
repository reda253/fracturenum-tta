"""Checks for the hotspot layer (docs/plan_cartography.md §8)."""
import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Polygon

from src import config, spatial

needs_hotspots = pytest.mark.skipif(
    not config.HOTSPOTS_OUT.exists(), reason="run `python -m src.spatial` first"
)
needs_global = pytest.mark.skipif(
    not config.HOTSPOTS_GLOBAL_OUT.exists(), reason="run `python -m src.spatial` first"
)
needs_geometry = pytest.mark.skipif(
    not config.FEATURES_GPKG.exists(), reason="run `make features` first"
)

CLASSES = {"HH", "LH", "LL", "HL", "ns"}


def _grid(values):
    """Square grid of touching 1 km cells in EPSG:32630, row-major."""
    n = int(round(len(values) ** 0.5))
    cells = []
    for row in range(n):
        for col in range(n):
            x, y = col * 1000, -row * 1000
            cells.append(Polygon([(x, y), (x + 1000, y), (x + 1000, y + 1000), (x, y + 1000)]))
    return gpd.GeoDataFrame(
        {"value": values}, geometry=cells, crs="EPSG:32630"
    ).reset_index(drop=True)


def test_weights_are_row_standardised_and_have_no_island():
    gdf = _grid([1, 1, 1, 1, 1, 1, 1, 1, 1])
    w = spatial.weights(gdf, "queen")
    assert w.islands == []
    for neighbours in w.weights.values():
        assert pytest.approx(sum(neighbours), abs=1e-9) == 1.0


def test_lisa_finds_hh_inside_the_high_block():
    # 5 x 5 grid, a 3 x 3 high block in the top-left corner
    size = 5
    high = [index for index in range(size * size)
            if (index // size) < 3 and (index % size) < 3]
    values = [100.0 if index in high else 0.0 for index in range(size * size)]
    gdf = _grid(values)
    w = spatial.weights(gdf, "queen")
    local, threshold = spatial.local_moran(gdf["value"], w)
    assert threshold > 0
    found = local[local["lisa_class"] == "HH"]
    assert len(found) > 0                      # LISA does find the cluster
    assert set(found.index) <= set(high)       # and only inside the high block
    assert not (local.loc[high, "lisa_class"] == "LL").any()
    assert set(local["lisa_class"]) <= CLASSES


def test_two_runs_with_seed_42_give_the_same_classes():
    gdf = _grid([100, 100, 0, 100, 100, 0, 0, 0, 0])
    w = spatial.weights(gdf, "queen")
    first, _ = spatial.local_moran(gdf["value"], w)
    second, _ = spatial.local_moran(gdf["value"], w)
    assert first["lisa_class"].tolist() == second["lisa_class"].tolist()
    assert np.allclose(first["p"], second["p"])


@needs_geometry
def test_real_weights_have_no_island():
    gdf, _ = spatial.load()
    w = spatial.weights(gdf, "queen")
    assert len(w.neighbors) == config.N_COMMUNES
    assert w.islands == []
    assert all(pytest.approx(sum(weights), abs=1e-9) == 1.0
               for weights in w.weights.values())


@needs_hotspots
def test_hotspots_table():
    table = pd.read_csv(config.HOTSPOTS_OUT, dtype={"code_commune": str})
    assert len(table) == config.N_COMMUNES
    assert table["code_commune"].is_unique
    for column in ["lisa_class", "lisa_class_bv"] + [
        f"lisa_class_{axis}" for axis in "ABCD"
    ]:
        assert column in table.columns
        assert set(table[column].dropna()) <= CLASSES
    assert table["gi_z"].notna().all()
    assert table["lisa_p"].between(0, 1).all()
    assert table["lisa_p_fdr"].dtype == bool
    # the FDR flag must agree with the classes: significant <=> not "ns"
    assert (table["lisa_p_fdr"] == (table["lisa_class"] != "ns")).all()


@needs_global
def test_global_table_reports_moran_for_the_ivnc():
    table = pd.read_csv(config.HOTSPOTS_GLOBAL_OUT)
    assert "ivnc" in set(table["variable"])
    row = table.set_index("variable").loc["ivnc"]
    assert -1 <= row["moran_i"] <= 1
    assert 0 <= row["moran_p"] <= 1
    assert row["n_hh"] + row["n_lh"] + row["n_ll"] + row["n_hl"] + row["n_ns"] == 146
    assert not np.isnan(row["knn6_changed"])


def test_permutation_floor_is_reachable():
    """999 permutations cannot reach a BH threshold of alpha/146 = 0.00034."""
    n = config.N_COMMUNES
    floor = 1.0 / (config.SPATIAL_PERMUTATIONS + 1)
    smallest_possible_threshold = config.LISA_ALPHA / n
    assert floor < smallest_possible_threshold, (
        f"{config.SPATIAL_PERMUTATIONS} permutations give a floor of {floor:.5f}, "
        f"above the smallest BH threshold {smallest_possible_threshold:.5f}"
    )


def test_unreachable_threshold_raises():
    """The guard turns a silent impossible result into a loud failure."""
    with pytest.raises(ValueError, match="below the permutation floor"):
        spatial._check_permutation_floor(1e-6, config.N_COMMUNES)


def test_reachable_threshold_passes_through():
    assert spatial._check_permutation_floor(0.01, config.N_COMMUNES) == 0.01
