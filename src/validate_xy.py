"""Douar-level check of the accessibility model with the confidential HCP XY.

CONFIDENTIAL INPUT. The Datathon organizers sent the WGS84 coordinates of the
149 douars of Tanger-Assilah for testing only: they must never be shared,
committed, uploaded or mapped point by point. This script therefore

* writes the per-douar comparison to ``data/interim/xy_validation_douars.csv``
  (git-ignored and docker-ignored), without coordinates or douar names;
* writes only aggregate metrics to ``data/processed/xy_validation_summary.csv``.

The per-douar file has no coordinates, but it keeps the douar code: joined with
the HCP douar workbook it re-identifies the douars. It must never travel in a
submission archive, a shared folder or a notebook output.

It reuses the road graph and service classes of ``src.accessibility`` on
purpose: the point is to test *that* model, so the code must not be copied.

It compares, for each douar, the distances published by HCP (douar workbook,
2nd sheet) with the same distances measured on our OSM model:

* paved road: straight line to the nearest paved OSM road segment;
* drivable road: straight line to the nearest node of the road graph;
* primary school, collège / lycée, health: straight line from the douar to its
  graph node + shortest road distance to the nearest service of the class;
* demand points: straight line to the nearest settlement of ``population``.

Not part of ``make``: run by hand, ``python -m src.validate_xy``.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from src import config
from src.accessibility import (
    Snapper, _csr, build_graph, classify_pois, dedupe_pois, load_osm,
)
from src.population import SETTLEMENTS
from src.utils import hcp_code as _code, to_float as _to_float

PAVED = {
    "motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
    "secondary", "secondary_link", "tertiary", "tertiary_link", "residential",
    "living_street",
}
# HCP column of the douar workbook (2nd sheet) -> our measure
HCP_DISTANCES = {
    18: "paved_road",
    19: "drivable_road",
    20: "primary_school",
    21: "college",
    22: "lycee",
    23: "health",
}
SERVICE_CLASS = {
    "primary_school": "school_any",
    "college": "school_secondary",
    "lycee": "school_secondary",
    "health": "health",
}
WITHIN_KM = 2.0


def read_xy(path=None) -> pd.DataFrame:
    """Douar code and WGS84 coordinates (kept in memory only)."""
    path = path or sorted(config.DATATHON_DIR.glob(config.XY_DOUARS_GLOB))[-1]
    raw = pd.read_excel(path, header=None).iloc[1:]
    out = pd.DataFrame({
        "code_douar": raw[0].map(_code),
        "lat": pd.to_numeric(raw[8], errors="coerce"),
        "lon": pd.to_numeric(raw[9], errors="coerce"),
    }).dropna()
    return out.reset_index(drop=True)


def read_hcp_distances(path=None) -> pd.DataFrame:
    path = path or sorted(config.DATATHON_DIR.glob(config.DOUARS_DATATHON_GLOB))[-1]
    raw = pd.read_excel(path, sheet_name=1, header=None)
    data = raw[pd.to_numeric(raw[8], errors="coerce").notna()]
    out = pd.DataFrame({"code_douar": data[0].map(_code)})
    for column, name in HCP_DISTANCES.items():
        out[f"hcp_{name}_km"] = data[column].map(_to_float).to_numpy()
    return out


def osm_distances(douars: gpd.GeoDataFrame) -> pd.DataFrame:
    """OSM-model distances (km) from each douar, in the metric CRS."""
    nodes, edges, pois = load_osm()
    xy, _, _, edge_table, in_main = build_graph(nodes, edges)
    snap = Snapper(xy, in_main)
    x, y = douars.geometry.x.to_numpy(), douars.geometry.y.to_numpy()
    node, snap_m = snap(x, y)

    out = pd.DataFrame(index=douars.index)
    out["osm_drivable_road_km"] = snap_m / 1000.0

    paved = edge_table[edge_table["highway"].isin(PAVED)]
    tree = cKDTree(np.column_stack([paved["mx"], paved["my"]]))
    out["osm_paved_road_km"] = tree.query(np.column_stack([x, y]))[0] / 1000.0

    km_graph = _csr(edge_table["i"], edge_table["j"],
                    np.maximum(edge_table["km"].to_numpy(), 1e-6), len(xy))
    services = dedupe_pois(classify_pois(pois))
    for measure, cls in SERVICE_CLASS.items():
        group = services[services["class"].eq(cls)]
        targets = np.unique(snap(group.geometry.x, group.geometry.y)[0])
        network = dijkstra(km_graph, directed=False, indices=targets, min_only=True)
        out[f"osm_{measure}_km"] = snap_m / 1000.0 + network[node]

    settlements = gpd.read_file(SETTLEMENTS).to_crs(config.CRS_METRIC)
    centres = settlements.geometry.representative_point()
    tree = cKDTree(np.column_stack([centres.x, centres.y]))
    out["settlement_km"] = tree.query(np.column_stack([x, y]))[0] / 1000.0
    return out


def summarise(table: pd.DataFrame) -> pd.DataFrame:
    """Aggregate agreement metrics: the only output that may leave the machine."""
    rows = []
    for measure in HCP_DISTANCES.values():
        hcp, osm = table[f"hcp_{measure}_km"], table[f"osm_{measure}_km"]
        ok = hcp.notna() & osm.notna() & np.isfinite(osm)
        if ok.sum() < 10:
            continue
        h, o = hcp[ok], osm[ok]
        rows.append({
            "measure": measure,
            "n_douars": int(ok.sum()),
            "spearman": round(float(h.corr(o, method="spearman")), 3),
            "median_hcp_km": round(float(h.median()), 2),
            "median_osm_km": round(float(o.median()), 2),
            "median_abs_diff_km": round(float((o - h).abs().median()), 2),
            f"share_within_{WITHIN_KM:g}km_pct": round(
                float(100 * ((o - h).abs() <= WITHIN_KM).mean()), 1),
        })
    s = table["settlement_km"].dropna()
    rows.append({
        "measure": "nearest_settlement", "n_douars": int(len(s)), "spearman": np.nan,
        "median_hcp_km": np.nan, "median_osm_km": round(float(s.median()), 2),
        "median_abs_diff_km": np.nan,
        f"share_within_{WITHIN_KM:g}km_pct": round(float(100 * (s <= WITHIN_KM).mean()), 1),
    })
    return pd.DataFrame(rows)


def main() -> None:
    xy = read_xy()
    douars = gpd.GeoDataFrame(
        xy[["code_douar"]], geometry=gpd.points_from_xy(xy["lon"], xy["lat"]),
        crs=config.CRS_WGS84,
    ).to_crs(config.CRS_METRIC)
    table = xy[["code_douar"]].merge(read_hcp_distances(), on="code_douar", how="left")
    table = pd.concat([table, osm_distances(douars)], axis=1)

    # per-douar detail: no coordinates, no names, git-ignored
    table.to_csv(config.XY_VALIDATION_DOUARS, index=False)
    summary = summarise(table)
    summary.to_csv(config.XY_VALIDATION_SUMMARY, index=False)
    print(f"douars with XY        {len(xy)}")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
