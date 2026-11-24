"""Tests for the M3 connectivity layer.

The first block tests the logic on small synthetic data (no download needed).
The last block checks the committed output files and is skipped when they are
absent.
"""
import numpy as np
import pandas as pd
import pytest

from src import connectivity as cn


# ---------------------------------------------------------------- quadkeys
def test_tile_to_quadkey_known_values():
    assert cn.tile_to_quadkey(0, 0, 1) == "0"
    assert cn.tile_to_quadkey(1, 0, 1) == "1"
    assert cn.tile_to_quadkey(0, 1, 1) == "2"
    assert cn.tile_to_quadkey(1, 1, 1) == "3"


def test_bbox_prefixes_cover_a_point_inside():
    prefixes = set(cn.bbox_quadkey_prefixes(cn.bbox_lonlat(), cn.CLIP_ZOOM))
    x, y = cn.lonlat_to_tile(-5.80, 35.77, 16)  # Tanger
    assert cn.tile_to_quadkey(x, y, 16)[: cn.CLIP_ZOOM] in prefixes


def test_bbox_prefixes_exclude_a_far_point():
    prefixes = set(cn.bbox_quadkey_prefixes(cn.bbox_lonlat(), cn.CLIP_ZOOM))
    x, y = cn.lonlat_to_tile(-7.6, 33.6, 16)  # Casablanca
    assert cn.tile_to_quadkey(x, y, 16)[: cn.CLIP_ZOOM] not in prefixes


# ---------------------------------------------------------------- quality
def test_quality_flag():
    flags = cn.quality_flag([100, 29, 100, 0, 100], [20, 20, 9, 0, 20], [5, 5, 5, np.nan, np.nan])
    assert list(flags) == ["observed", "low_sample", "low_sample", "missing", "missing"]


def _tiles(rows):
    base = {"year": 2026, "quarter": 3, "ul_mbps": 5.0, "lat_ms": 30.0, "devices": 20.0}
    return pd.DataFrame([{**base, **r} for r in rows])


def test_median_is_weighted_by_population_not_by_tests():
    tiles = _tiles([
        {"code_commune": "A", "quadkey": "q1", "dl_mbps": 10.0, "tests": 1000, "pop_tile": 1},
        {"code_commune": "A", "quadkey": "q2", "dl_mbps": 50.0, "tests": 1, "pop_tile": 900},
    ])
    table = cn.summarise(cn.pool_tiles(tiles, [(2026, 3)]), ["A"])
    assert table.loc["A", "dl_mbps_wmed"] == 50.0  # the populated tile decides


def test_tile_pooled_over_quarters_is_not_counted_twice():
    tiles = _tiles([
        {"code_commune": "A", "quadkey": "q1", "dl_mbps": 10.0, "tests": 30, "pop_tile": 100, "quarter": 3},
        {"code_commune": "A", "quadkey": "q1", "dl_mbps": 20.0, "tests": 10, "pop_tile": 100, "quarter": 2},
    ])
    pooled = cn.pool_tiles(tiles, [(2026, 2), (2026, 3)])
    assert len(pooled) == 1
    assert pooled.loc[0, "dl_mbps"] == pytest.approx((10 * 30 + 20 * 10) / 40)
    assert pooled.loc[0, "tests"] == 40


def test_commune_without_tiles_is_nan_and_missing_never_zero():
    tiles = _tiles([{"code_commune": "A", "quadkey": "q1", "dl_mbps": 10.0, "tests": 50, "pop_tile": 10}])
    table = cn.summarise(cn.pool_tiles(tiles, [(2026, 3)]), ["A", "B"])
    assert np.isnan(table.loc["B", "dl_mbps_wmed"])
    assert table.loc["B", "flag"] == "missing"


def test_tiles_without_population_give_nan_not_a_fake_value():
    tiles = _tiles([{"code_commune": "A", "quadkey": "q1", "dl_mbps": 10.0, "tests": 50, "pop_tile": 0}])
    table = cn.summarise(cn.pool_tiles(tiles, [(2026, 3)]), ["A"])
    assert np.isnan(table.loc["A", "dl_mbps_wmed"])
    assert table.loc["A", "flag"] == "missing"


def test_trend_needs_both_periods_to_be_observed():
    def rows(code, early_tests, late_tests):
        return [
            {"code_commune": code, "quadkey": code + "e", "dl_mbps": 10.0, "tests": early_tests,
             "devices": 20.0, "pop_tile": 50, "year": 2025, "quarter": 1},
            {"code_commune": code, "quadkey": code + "l", "dl_mbps": 20.0, "tests": late_tests,
             "devices": 20.0, "pop_tile": 50, "year": 2026, "quarter": 3},
        ]
    tiles = _tiles(rows("A", 100, 100) + rows("B", 5, 100) + rows("C", 100, 5))
    trend = cn.mobile_trend(tiles, ["A", "B", "C", "D"])
    assert trend["A"] == pytest.approx(100.0)
    assert np.isnan(trend["B"]) and np.isnan(trend["C"]) and np.isnan(trend["D"])


# ---------------------------------------------------------------- OpenCellID
def test_group_sites_merges_close_cells_only():
    x = np.array([0.0, 100.0, 5000.0, 5100.0, 20000.0])
    y = np.zeros(5)
    labels = cn.group_sites(x, y, radius=150.0)
    assert labels[0] == labels[1]
    assert labels[2] == labels[3]
    assert len({labels[0], labels[2], labels[4]}) == 3


def test_build_sites_is_4g_if_any_cell_is_lte():
    cells = pd.DataFrame({"x_m": [0.0, 50.0, 9000.0], "y_m": [0.0, 0.0, 0.0],
                          "code_commune": ["A", "A", "B"], "radio": ["GSM", "LTE", "UMTS"],
                          "net": [1, 2, 1]})
    sites = cn.build_sites(cells)
    assert len(sites) == 2
    assert sites.sort_values("x_m")["is_4g"].tolist() == [True, False]


def test_distance_to_sites_weighted_and_thresholds():
    # commune 0: two cells at 2 km and 12 km from the only site, equal population
    site_xy = np.array([[0.0, 0.0]])
    out = cn.distance_to_sites(
        cell_x=np.array([2000.0, 12000.0, 500.0]), cell_y=np.zeros(3),
        cell_pop=np.array([100.0, 100.0, 50.0]), cell_idx=np.array([0, 0, 1]),
        site_xy=site_xy, n_communes=3)
    assert out.loc[0, "dist_4g_wmean_km"] == pytest.approx(7.0)
    assert out.loc[0, "pop_far_3km"] == pytest.approx(50.0)
    assert out.loc[0, "pop_far_10km"] == pytest.approx(50.0)
    assert out.loc[1, "pop_far_3km"] == 0.0
    assert np.isnan(out.loc[2, "dist_4g_wmean_km"])  # no cell: stays NaN


def test_distance_without_sites_is_all_nan():
    out = cn.distance_to_sites(np.array([0.0]), np.array([0.0]), np.array([10.0]),
                               np.array([0]), np.empty((0, 2)), 1)
    assert out.isna().all().all()


def _cells(**over):
    base = {"radio": "LTE", "mcc": 604, "net": 1, "area": 10, "cell": 1, "unit": 0,
            "lon": -5.8, "lat": 35.7, "samples": 3, "updated": 1_700_000_000}
    return {**base, **over}


def test_clean_opencellid_requires_at_least_two_samples():
    df = pd.DataFrame([
        _cells(cell=1, samples=1),
        _cells(cell=2, samples=2),
        _cells(cell=3, samples=0),
    ])

    out = cn.clean_opencellid(df)

    assert out["cell"].tolist() == [2]


def test_clean_opencellid_accepts_datetime_updated():
    df = pd.DataFrame([_cells()])
    df["updated"] = pd.to_datetime(df["updated"], unit="s")
    assert len(cn.clean_opencellid(df)) == 1


def test_loader_uses_raw_file_when_available():
    import gzip
    import tempfile
    from pathlib import Path

    old_raw, old_fb = cn.RAW, cn.OCID_FALLBACK

    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            cn.RAW = tmp / "raw"
            cn.OCID_FALLBACK = tmp / "missing.parquet"

            assert cn.load_opencellid_cells() == (None, None)

            raw_dir = cn.RAW / "opencellid"
            raw_dir.mkdir(parents=True)

            with gzip.open(raw_dir / "604.csv.gz", "wt") as handle:
                handle.write(
                    "radio,mcc,net,area,cell,unit,lon,lat,range,samples,"
                    "changeable,created,updated,averageSignal\n"
                    "LTE,604,1,10,1,0,-5.8,35.7,100,3,1,"
                    "1500000000,1700000000,0\n"
                )

            cells, source = cn.load_opencellid_cells()

            assert len(cells) == 1
            assert source.startswith("raw file")

    finally:
        cn.RAW, cn.OCID_FALLBACK = old_raw, old_fb


def test_loader_does_not_use_tracked_fallback_without_raw_file():
    import tempfile
    from pathlib import Path

    old_raw, old_fb = cn.RAW, cn.OCID_FALLBACK

    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)

            cn.RAW = tmp / "raw"
            cn.OCID_FALLBACK = tmp / "cells.parquet"

            cn.OCID_FALLBACK.parent.mkdir(parents=True, exist_ok=True)

            frame = pd.DataFrame([
                _cells(),
                _cells(cell=2, radio="UMTS")
            ])

            frame.to_parquet(cn.OCID_FALLBACK)

            cells, source = cn.load_opencellid_cells()

            assert cells is None
            assert source is None

    finally:
        cn.RAW, cn.OCID_FALLBACK = old_raw, old_fb


# ---------------------------------------------------------------- ANRT
def test_anrt_crosswalk_is_valid():
    df = pd.read_csv(cn.ANRT_CROSSWALK, encoding="utf-8-sig")
    assert cn.validate_anrt(df) == []


def test_anrt_validation_catches_the_mixed_up_smartphone_value():
    df = pd.read_csv(cn.ANRT_CROSSWALK, encoding="utf-8-sig")
    mask = (df.indicateur == "utilisation_internet") & (df.annee == 2019) & (df.niveau == "national")
    df.loc[mask, "valeur_pct"] = 77.5
    assert any("inconsistent" in e for e in cn.validate_anrt(df))


# ---------------------------------------------------------------- province validation
def test_hcp_province_rates_ignores_mobile_and_computer_dimensions():
    rates = pd.DataFrame({
        "dimension": ["province", "province", "mobile_province", "ordinateur_province"],
        "category": ["Tanger-Assilah", "M'diq-Fnideq", "Tanger-Assilah", "Tanger-Assilah"],
        "rate_pct": [68.3, 59.8, 76.8, 9.6],
    })
    lookup = cn.hcp_province_rates(rates)
    assert lookup[cn._norm_name("Tanger-Assilah")] == 68.3
    assert lookup[cn._norm_name("M'diq-Fnideq")] == 59.8
    assert len(lookup) == 2


def test_province_name_matching_ignores_accents_and_punctuation():
    assert cn._norm_name("Tétouan") == cn._norm_name("TETOUAN")
    assert cn._norm_name("M'diq-Fnideq") == cn._norm_name("Mdiq Fnideq")


# ---------------------------------------------------------------- outputs
def _output():
    if not cn.OUT_COMMUNES.exists():
        pytest.skip("connectivity_communes.csv not built yet")
    return pd.read_csv(cn.OUT_COMMUNES, dtype={"code_commune": str})


def test_output_has_146_unique_communes():
    df = _output()
    assert len(df) == 146 and df["code_commune"].is_unique


def test_output_codes_match_reference():
    df = _output()
    if not cn.COMMUNES_FILE.exists():
        pytest.skip("communes_ref.gpkg not available")
    import geopandas as gpd

    ref = gpd.read_file(cn.COMMUNES_FILE)
    assert set(df["code_commune"]) == set(ref["code_commune"].astype(str))


def test_output_ranges_and_no_raw_counts():
    df = _output()
    assert set(df.columns) == {"code_commune", *cn.FEATURE_COLUMNS, *cn.FLAG_COLUMNS}
    for col in cn.FEATURE_COLUMNS:
        if col.endswith("_pct") and col != "mobile_dl_trend_pct":
            assert df[col].dropna().between(0, 100).all(), col
        if col.endswith(("_mbps_wmed", "_ms_wmed", "_km", "_per_1000")):
            assert (df[col].dropna() >= 0).all(), col


def test_flags_use_shared_vocabulary():
    df = _output()
    allowed = {"observed", "low_sample", "missing"}
    for col in cn.FLAG_COLUMNS:
        assert set(df[col].unique()) <= allowed, col


def test_nan_means_missing_flag():
    df = _output()
    for kind in cn.KINDS:
        nan = df[f"{kind}_dl_mbps_wmed"].isna()
        assert (df.loc[nan, f"flag_{kind}_speed"] == "missing").all()


def test_every_column_is_in_the_dictionary():
    if not cn.DICTIONARY.exists():
        pytest.skip("data/dictionary.csv not available")
    dico = pd.read_csv(cn.DICTIONARY, encoding="utf-8-sig", dtype=str)
    key = next((c for c in dico.columns if c.strip().lower() == "column"), None)
    assert key is not None
    assert set(cn.FEATURE_COLUMNS + cn.FLAG_COLUMNS) <= set(dico[key])

def test_trend_flag_matches_the_trend_value():
    df = _output()
    observed = df["flag_mobile_dl_trend"] == "observed"
    assert df.loc[observed, "mobile_dl_trend_pct"].notna().all()
    assert df.loc[~observed, "mobile_dl_trend_pct"].isna().all()
