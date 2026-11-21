"""Roads, public services and travel times (axis D, Enclavement).

Every populated 100 m cell of the calibrated grid walks to the nearest road
node (Tobler's hiking function on the 30 m slope), then drives on the OSM road
graph to the nearest service of each class. Commune features are the
population-weighted means of these times. The settlement clusters get the same
treatment and become the demand points of the optimisation.

Shortest paths use scipy's Dijkstra on an undirected graph: one-way streets only
matter inside city centres, where every time is a few minutes anyway.

Outputs
-------
data/interim/osm_{nodes,roads,pois}_tta.parquet   pbf parsed once (slow, ~7 min)
data/processed/services_tta.gpkg                  classified, deduplicated services
data/processed/accessibility_communes.csv         the layer output
data/processed/candidate_sites.gpkg               optimisation: existing public buildings
data/processed/demand_points.gpkg                 optimisation: settlements
data/processed/travel_matrix.parquet              optimisation: minutes, pairs <= 90 min
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import urllib.request

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from rapidfuzz import fuzz
from scipy.spatial import cKDTree

from src import config
from src.population import DEM_MOSAIC, GRID_CAL, SETTLEMENTS, SLOPE_30M, commune_index
from src.utils import norm, save_processed

NODES_CACHE = config.INTERIM / "osm_nodes_tta.parquet"
ROADS_CACHE = config.INTERIM / "osm_roads_tta.parquet"
POIS_CACHE = config.INTERIM / "osm_pois_tta.parquet"
PLACES_CACHE = config.INTERIM / "osm_places_tta.parquet"

# higher rank wins when several places match a commune name equally well
PLACE_RANK = {"city": 5, "town": 4, "village": 3, "suburb": 2, "hamlet": 1, "locality": 0}
SEAT_MATCH_MIN = 85  # rapidfuzz score for a place name to count as the commune seat
SEAT_LIMIT_MIN = 720  # search radius (minutes) when routing to the own-commune seat

SERVICES = config.PROCESSED / "services_tta.gpkg"
OUT_CSV = config.PROCESSED / "accessibility_communes.csv"
CANDIDATES = config.PROCESSED / "candidate_sites.gpkg"
DEMAND = config.PROCESSED / "demand_points.gpkg"
MATRIX = config.PROCESSED / "travel_matrix.parquet"
SEATS_CSV = config.PROCESSED / "commune_seats.csv"

CHUNK = 64  # sources per Dijkstra call when building the travel matrix

# --- point-of-interest classes --------------------------------------------
# A name pattern only counts on a "neutral" feature, so a café called
# "Café de la Commune" or a school called "Groupe scolaire Commune X" is not
# taken for a town hall.
COMMERCIAL = {
    "restaurant", "cafe", "fast_food", "bar", "pub", "nightclub", "ice_cream",
    "pharmacy", "fuel", "bank", "atm", "bureau_de_change", "money_transfer",
    "car_rental", "car_wash", "parking", "parking_entrance", "taxi", "bench",
    "toilets", "waste_basket", "drinking_water", "fountain", "place_of_worship",
    "marketplace", "vending_machine", "shelter", "bicycle_parking",
}
SCHOOLS = {"school", "college", "university", "kindergarten"}
HEALTH = {"hospital", "clinic", "doctors", "dentist"}

ADMIN_RE = (
    r"\bcommune\b|جماعة|ca[iï]dat|\bca[iï]d\b|قيادة|pachalik|باشوية|"
    r"municipalit|بلدية|annexe administrative|ملحقة إدارية"
)
POST_RE = r"\bbarid\b|بريد|\bposte\b|poste maroc"
HEALTH_RE = r"centre de sant|\bcsr\b|dispensaire|مستوصف|مركز صحي|المركز الصحي|h[oô]pital|مستشفى"
SECONDARY_RE = r"lyc[eé]e|ثانوي|coll[eè]ge|إعدادي|اعدادي"
YOUTH_RE = r"dar ch?ab+ab|دار الشباب|foyer f[eé]minin|نادي نسوي|centre socio|مركب سوسيو|maison de jeunes"
CYBER_RE = r"\bcyber"


# --- source ---------------------------------------------------------------

def download(force: bool = False):
    """Fetch the Geofabrik Morocco extract if it is not on disk yet.

    Streams to ``.part`` and renames at the end, so an interrupted download is
    never mistaken for a complete file on the next run.
    """
    path = config.OSM_PBF
    if path.exists() and not force:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    print(f"downloading {config.OSM_PBF_URL}")
    with urllib.request.urlopen(config.OSM_PBF_URL, timeout=300) as src, part.open("wb") as dst:
        shutil.copyfileobj(src, dst, length=1 << 20)
    part.replace(path)
    print(f"  -> {path} ({path.stat().st_size / 1e6:.0f} MB)")
    return path


def _tags(series) -> list[dict]:
    out = []
    for value in series:
        if isinstance(value, dict):
            out.append(value)
        elif isinstance(value, str) and value:
            try:
                out.append(json.loads(value))
            except ValueError:
                out.append({})
        else:
            out.append({})
    return out


def load_osm(force: bool = False):
    """Road nodes, road edges and points of interest inside ``TTA_BBOX``.

    Parsing the pbf takes ~7 minutes, so the result is cached in data/interim.
    """
    caches = (NODES_CACHE, ROADS_CACHE, POIS_CACHE)
    if all(p.exists() for p in caches) and not force:
        return tuple(gpd.read_parquet(p) for p in caches)

    import pyrosm  # slow import, only needed on a cold cache

    download()
    osm = pyrosm.OSM(str(config.OSM_PBF), bounding_box=list(config.TTA_BBOX))

    # our own highway filter: pyrosm's "driving" profile may drop tracks
    nodes, edges = osm.get_network(network_type="all", nodes=True)
    edges = edges.loc[
        edges["highway"].isin(config.ROAD_SPEEDS), ["u", "v", "highway", "length", "geometry"]
    ].reset_index(drop=True)
    used = np.union1d(edges["u"].to_numpy(), edges["v"].to_numpy())
    nodes = nodes.loc[nodes["id"].isin(used), ["id", "geometry"]].reset_index(drop=True)

    pois = osm.get_pois(
        custom_filter={"amenity": True, "office": ["government"], "healthcare": True}
    )
    tags = _tags(pois["tags"]) if "tags" in pois else [{}] * len(pois)
    keep = gpd.GeoDataFrame(
        {
            "osm_id": pois["id"].astype("int64").to_numpy(),
            "osm_type": pois.get("osm_type", pd.Series("", index=pois.index)).astype(str).to_numpy(),
            "name": pois.get("name", pd.Series(None, index=pois.index)).to_numpy(),
            "amenity": pois.get("amenity", pd.Series(None, index=pois.index)).to_numpy(),
            "office": pois.get("office", pd.Series(None, index=pois.index)).to_numpy(),
            "healthcare": [t.get("healthcare") for t in tags],
            "name_fr": [t.get("name:fr") for t in tags],
            "name_ar": [t.get("name:ar") for t in tags],
        },
        geometry=pois.geometry.to_numpy(),
        crs=config.CRS_WGS84,
    )
    if "healthcare" in pois:  # promoted to a column when the filter names it
        keep["healthcare"] = keep["healthcare"].fillna(pois["healthcare"].to_numpy())

    config.INTERIM.mkdir(parents=True, exist_ok=True)
    nodes.to_parquet(NODES_CACHE)
    edges.to_parquet(ROADS_CACHE)
    keep.to_parquet(POIS_CACHE)
    print(f"cached {len(nodes):,} nodes, {len(edges):,} road edges, {len(keep):,} POIs")
    return nodes, edges, keep


def load_places(force: bool = False) -> gpd.GeoDataFrame:
    """OSM ``place=*`` nodes (towns, villages, hamlets...) inside ``TTA_BBOX``, cached."""
    if PLACES_CACHE.exists() and not force:
        return gpd.read_parquet(PLACES_CACHE)

    import pyrosm

    download()
    osm = pyrosm.OSM(str(config.OSM_PBF), bounding_box=list(config.TTA_BBOX))
    raw = osm.get_data_by_custom_criteria(
        custom_filter={"place": list(PLACE_RANK)},
        keep_nodes=True,
        keep_ways=False,
        keep_relations=False,
    )
    tags = _tags(raw["tags"]) if "tags" in raw else [{}] * len(raw)
    places = gpd.GeoDataFrame(
        {
            "osm_id": raw["id"].astype("int64").to_numpy(),
            "place": raw["place"].astype(str).to_numpy(),
            "name": [
                n if isinstance(n, str) and n else t.get("name")
                for n, t in zip(raw.get("name", pd.Series(None, index=raw.index)), tags)
            ],
            "name_fr": [t.get("name:fr") for t in tags],
            "name_ar": [t.get("name:ar") for t in tags],
        },
        geometry=raw.geometry.to_numpy(),
        crs=config.CRS_WGS84,
    )
    places = places[places.geom_type.eq("Point")].reset_index(drop=True)
    places.to_parquet(PLACES_CACHE)
    print(f"cached {len(places):,} OSM places")
    return places


# --- services -------------------------------------------------------------

def classify_pois(pois: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """One row per (feature, class): a lycée is both school_secondary and school_any."""
    a = pois["amenity"].fillna("").astype(str)
    h = pois["healthcare"].fillna("").astype(str)
    text = (
        pois["name"].fillna("") + " " + pois["name_fr"].fillna("") + " " + pois["name_ar"].fillna("")
    ).str.lower()

    def says(pattern):
        return text.str.contains(pattern, regex=True, na=False)

    schoolish = a.isin(SCHOOLS)
    healthish = a.isin(HEALTH) | h.ne("")
    neutral = ~a.isin(COMMERCIAL) & ~schoolish & ~healthish
    # pharmacies and dentists are private shops, not a public health service
    private_care = a.isin({"pharmacy", "dentist"}) | h.isin({"pharmacy", "dentist"})
    healthish = healthish & ~private_care

    rules = {
        # bare office=government is not enough: in TTA it is mostly mistagged
        # shops ("Dg. ..." drogueries) and utilities (ONEE, ORMVA)
        "admin": a.eq("townhall") | (neutral & says(ADMIN_RE)),
        "post": a.eq("post_office") | (neutral & says(POST_RE)),
        "health": healthish | (neutral & says(HEALTH_RE)),
        "school_secondary": a.eq("college") | (schoolish & says(SECONDARY_RE)),
        "school_any": a.isin({"school", "college", "university"}),
        "youth_community": a.eq("community_centre") | (neutral & says(YOUTH_RE)),
        "library": a.eq("library"),
        "internet_cafe": a.eq("internet_cafe") | (~schoolish & ~healthish & says(CYBER_RE)),
        "bank_atm": a.isin({"bank", "atm"}),
    }

    points = pois.copy()
    polygons = ~points.geom_type.eq("Point")
    points.loc[polygons, "geometry"] = points.loc[polygons, "geometry"].representative_point()
    points = points.to_crs(config.CRS_METRIC)

    parts = []
    for cls, mask in rules.items():
        part = points.loc[mask.to_numpy()].copy()
        part["class"] = cls
        parts.append(part)
    return gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=config.CRS_METRIC)


def dedupe_pois(services: gpd.GeoDataFrame, radius: float = config.POI_MERGE_M):
    """Within each class, points closer than ``radius`` become one site (the first)."""
    keep = []
    for _, group in services.groupby("class", sort=False):
        xy = np.column_stack([group.geometry.x, group.geometry.y])
        pairs = cKDTree(xy).query_pairs(radius, output_type="ndarray")
        n = len(group)
        if len(pairs):
            graph = csr_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n))
            _, labels = connected_components(graph, directed=False)
        else:
            labels = np.arange(n)
        first = pd.Series(np.arange(n)).groupby(labels).min().to_numpy()
        keep.append(group.iloc[np.sort(first)])
    return gpd.GeoDataFrame(pd.concat(keep, ignore_index=True), crs=services.crs)


def assign_communes(points: gpd.GeoDataFrame, communes: gpd.GeoDataFrame):
    """Add ``code_commune``; points outside the 146 communes (Ceuta, buffer) are dropped."""
    joined = gpd.sjoin(
        points, communes[["code_commune", "geometry"]], how="inner", predicate="within"
    )
    joined = joined[~joined.index.duplicated()]
    return joined.drop(columns="index_right").reset_index(drop=True)


_AR_STRIP = re.compile(r"جماعة|بلدية|الجماعة|[ً-ْ\s\-'’]")


def _ar_key(s) -> str:
    """Arabic comparison key: drop 'commune', diacritics, spaces and a leading ال."""
    if not isinstance(s, str):
        return ""
    s = _AR_STRIP.sub("", s)
    return s[2:] if s.startswith("ال") else s


def _name_score(a: str, b: str) -> float:
    """Fuzzy score of two keys; partial matches only when the shorter key is not trivial.

    "sebtazzinate" vs "azzinate" scores 100 (weekday-market prefix dropped),
    while a 3-letter hamlet name cannot partially match every long name.
    """
    if not a or not b:
        return 0.0
    score = fuzz.ratio(a, b)
    short, long_ = sorted((a, b), key=len)
    if len(short) >= 5 and len(short) >= 0.5 * len(long_):
        score = max(score, fuzz.partial_ratio(a, b))
    return float(score)


def match_seats(communes, places, threshold: float = SEAT_MATCH_MIN) -> pd.DataFrame:
    """Best OSM place whose name matches the commune's, inside its polygon (+1 km).

    Rural communes are mostly named after their centre ("Tlata Rissana",
    "Bab Taza"), so the matching place is the best available seat.
    """
    places = places.to_crs(config.CRS_METRIC)
    places = places.assign(
        key=[norm(n) for n in places["name"]],
        key_fr=[norm(n) for n in places["name_fr"]],
        key_ar=[_ar_key(n) or _ar_key(m) for n, m in zip(places["name_ar"], places["name"])],
        rank=places["place"].map(PLACE_RANK).fillna(0),
    )
    rows = []
    for c in communes.itertuples():
        inside = places[places.within(c.geometry.buffer(1000))]
        if inside.empty:
            continue
        keys = {norm(c.name_fr), norm(getattr(c, "name_osm", "")), norm(getattr(c, "name_hcp", ""))} - {""}
        ar = _ar_key(getattr(c, "name_ar", None))
        best = None
        for p in inside.itertuples():
            score = max(
                [_name_score(k, p.key) for k in keys]
                + [_name_score(k, p.key_fr) for k in keys]
                + [_name_score(ar, p.key_ar)]
            )
            candidate = (score, p.rank)
            if score >= threshold and (best is None or candidate > best[0]):
                best = (candidate, p)
        if best is not None:
            (score, _), p = best
            rows.append(
                {
                    "code_commune": c.code_commune,
                    "name": p.name if isinstance(p.name, str) else p.name_ar,
                    "place": p.place,
                    "score": score,
                    "geometry": p.geometry,
                }
            )
    return gpd.GeoDataFrame(rows, geometry="geometry", crs=config.CRS_METRIC) if rows else gpd.GeoDataFrame(
        columns=["code_commune", "name", "place", "score", "geometry"], geometry="geometry", crs=config.CRS_METRIC
    )


def locate_seats(services, communes, settlements, places):
    """One or more seat points per commune, each with how it was located.

    ``observed``          an administration mapped in OSM inside the commune
    ``estimated_place``   OSM place whose name matches the commune's
    ``estimated_cluster`` largest settlement cluster (last resort)
    """
    services = services.copy()
    services["flag"] = "observed"
    have = set(services.loc[services["class"].eq("admin"), "code_commune"])

    todo = communes[~communes["code_commune"].isin(have)]
    matched = match_seats(todo, places)
    matched["flag"] = "estimated_place"

    left = set(todo["code_commune"]) - set(matched["code_commune"])
    largest = (
        settlements[settlements["code_commune"].isin(left)]
        .sort_values("pop", ascending=False)
        .drop_duplicates("code_commune")
    )
    clusters = gpd.GeoDataFrame(
        {"code_commune": largest["code_commune"].to_numpy(), "name": None, "flag": "estimated_cluster"},
        geometry=largest.geometry.to_numpy(),
        crs=config.CRS_METRIC,
    )

    added = pd.concat([matched.drop(columns=["place", "score"]), clusters], ignore_index=True)
    added["class"] = "admin"
    seats = gpd.GeoDataFrame(pd.concat([services, added], ignore_index=True), crs=config.CRS_METRIC)

    method = (
        seats[seats["class"].eq("admin")]
        .groupby("code_commune")["flag"].first()
        .reindex(communes["code_commune"])
    )
    return seats, method, matched


# --- road graph -----------------------------------------------------------

def _sample(path, x, y) -> np.ndarray:
    """Raster value at each (x, y) in the raster's CRS; NaN outside or on nodata."""
    with rasterio.open(path) as src:
        band = src.read(1).astype("float32")
        nodata = src.nodata
        rows, cols = rasterio.transform.rowcol(src.transform, x, y)
    rows, cols = np.asarray(rows), np.asarray(cols)
    out = np.full(len(rows), np.nan, dtype="float32")
    inside = (rows >= 0) & (rows < band.shape[0]) & (cols >= 0) & (cols < band.shape[1])
    out[inside] = band[rows[inside], cols[inside]]
    if nodata is not None and np.isfinite(nodata):
        out[out == nodata] = np.nan
    return out


def build_graph(nodes, edges):
    """Undirected graph of edge minutes, normal and winter, plus node coordinates.

    Returns ``(xy, normal, winter, edge_table, in_main)``: ``xy`` is in metres,
    ``in_main`` marks the nodes of the largest connected component, the only
    ones origins and services may snap to.
    """
    node_xy = nodes.to_crs(config.CRS_METRIC)
    xy = np.column_stack([node_xy.geometry.x, node_xy.geometry.y])
    position = pd.Series(np.arange(len(nodes)), index=nodes["id"].to_numpy())

    i = position.reindex(edges["u"].to_numpy()).to_numpy()
    j = position.reindex(edges["v"].to_numpy()).to_numpy()
    ok = ~(np.isnan(i) | np.isnan(j))
    e = pd.DataFrame(
        {
            "i": i[ok].astype(int),
            "j": j[ok].astype(int),
            "highway": edges["highway"].to_numpy()[ok],
            "km": edges["length"].to_numpy(dtype="float64")[ok] / 1000.0,
        }
    )
    e = e[e["i"] != e["j"]]
    e["mx"] = (xy[e["i"], 0] + xy[e["j"], 0]) / 2
    e["my"] = (xy[e["i"], 1] + xy[e["j"], 1]) / 2

    speed = e["highway"].map(config.ROAD_SPEEDS).astype("float64")
    winter = speed.copy()
    winter[e["highway"].eq("track")] = config.WINTER_TRACK_KMH
    elev = _sample(DEM_MOSAIC, e["mx"].to_numpy(), e["my"].to_numpy())
    mountain = e["highway"].eq("unclassified").to_numpy() & (elev > config.MOUNTAIN_ELEV_M)
    winter[mountain] = np.minimum(winter[mountain], config.WINTER_MOUNTAIN_UNCLASSIFIED_KMH)

    # explicit zeros are dropped by scipy; keep a tiny positive weight instead
    e["min"] = np.maximum(e["km"] / speed * 60.0, 1e-6)
    e["min_winter"] = np.maximum(e["km"] / winter * 60.0, 1e-6)

    n = len(nodes)
    normal = _csr(e["i"], e["j"], e["min"], n)
    cold = _csr(e["i"], e["j"], e["min_winter"], n)
    _, labels = connected_components(normal, directed=False)
    in_main = labels == np.bincount(labels).argmax()
    return xy, normal, cold, e, in_main


def _csr(i, j, w, n) -> csr_matrix:
    """Symmetric matrix keeping the fastest of parallel edges (csr would sum them)."""
    both = pd.DataFrame(
        {"a": np.concatenate([i, j]), "b": np.concatenate([j, i]), "w": np.concatenate([w, w])}
    )
    both = both.groupby(["a", "b"], sort=False)["w"].min().reset_index()
    return csr_matrix((both["w"].to_numpy(), (both["a"].to_numpy(), both["b"].to_numpy())), shape=(n, n))


class Snapper:
    """Nearest node of the main component."""

    def __init__(self, xy, in_main):
        self.ids = np.nonzero(in_main)[0]
        self.tree = cKDTree(xy[self.ids])

    def __call__(self, x, y):
        dist, k = self.tree.query(np.column_stack([x, y]))
        return self.ids[k], dist


def walk_kmh(slope_deg) -> np.ndarray:
    """Tobler's hiking function, capped at WALK_KMH, floored at WALK_MIN_KMH."""
    slope = np.where(np.isfinite(slope_deg), slope_deg, 0.0)
    v = 6.0 * np.exp(-3.5 * np.abs(np.tan(np.radians(slope)) + 0.05))
    return np.clip(v, config.WALK_MIN_KMH, config.WALK_KMH)


def walk_minutes(metres, slope_deg) -> np.ndarray:
    return metres / 1000.0 / walk_kmh(slope_deg) * 60.0


# --- origins --------------------------------------------------------------

def origins(communes: gpd.GeoDataFrame) -> pd.DataFrame:
    """Every populated cell of the calibrated grid, in metres, with its commune."""
    with rasterio.open(GRID_CAL) as src:
        grid = src.read(1)
        transform = src.transform
    wgs = communes.to_crs(config.CRS_WGS84)
    index = commune_index(wgs, grid.shape, transform)
    rows, cols = np.nonzero(np.isfinite(grid) & (grid > 0) & (index > 0))
    lon = transform.c + (cols + 0.5) * transform.a
    lat = transform.f + (rows + 0.5) * transform.e
    pts = gpd.GeoSeries(gpd.points_from_xy(lon, lat), crs=config.CRS_WGS84).to_crs(config.CRS_METRIC)
    return pd.DataFrame(
        {
            "x": pts.x.to_numpy(),
            "y": pts.y.to_numpy(),
            "pop": grid[rows, cols].astype("float64"),
            "commune": index[rows, cols] - 1,  # position in ``communes``
        }
    )


def nearest_times(graph, targets) -> np.ndarray:
    """Minutes from every node to the nearest target node (inf if unreachable)."""
    targets = np.unique(np.asarray(targets, dtype=int))
    if len(targets) == 0:
        return np.full(graph.shape[0], np.inf)
    return dijkstra(graph, directed=False, indices=targets, min_only=True)


def own_seat_times(graph, seat_nodes: dict, cell_node, cell_commune, n_communes) -> np.ndarray:
    """Minutes (network only) from each cell's node to its *own* commune's seat.

    Civil status, certificates and permits are handled by your own commune, so
    the nearest seat of a neighbouring commune does not count. One Dijkstra per
    commune, bounded by SEAT_LIMIT_MIN; beyond it the cell is unreachable (inf).
    """
    out = np.full(len(cell_node), np.inf)
    for k in range(n_communes):
        mine = np.nonzero(cell_commune == k)[0]
        nodes = seat_nodes.get(k)
        if len(mine) == 0 or nodes is None or len(nodes) == 0:
            continue
        d = dijkstra(
            graph, directed=False, indices=np.unique(nodes), min_only=True, limit=SEAT_LIMIT_MIN
        )
        out[mine] = d[cell_node[mine]]
    return out


# --- features -------------------------------------------------------------

def _by_commune(values, weights, commune, n) -> np.ndarray:
    """Weighted mean per commune over finite values."""
    ok = np.isfinite(values)
    num = np.bincount(commune[ok], weights=(values * weights)[ok], minlength=n)
    den = np.bincount(commune[ok], weights=weights[ok], minlength=n)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(den > 0, num / den, np.nan)


def _share_over(values, weights, commune, n, limit) -> np.ndarray:
    """% of population with ``values > limit``; unreachable counts as over."""
    over = np.bincount(commune, weights=weights * ~(values <= limit), minlength=n)
    total = np.bincount(commune, weights=weights, minlength=n)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(total > 0, over / total * 100.0, np.nan)


def road_features(edge_table, communes) -> pd.DataFrame:
    """Road km per km² and share of tracks, each edge assigned by its midpoint."""
    mid = gpd.GeoDataFrame(
        edge_table[["highway", "km"]],
        geometry=gpd.points_from_xy(edge_table["mx"], edge_table["my"]),
        crs=config.CRS_METRIC,
    )
    joined = gpd.sjoin(mid, communes[["code_commune", "geometry"]], predicate="within")
    joined = joined[~joined.index.duplicated()]
    total = joined.groupby("code_commune")["km"].sum()
    track = joined[joined["highway"].eq("track")].groupby("code_commune")["km"].sum()
    codes = communes["code_commune"]
    total = total.reindex(codes, fill_value=0.0).to_numpy()
    track = track.reindex(codes, fill_value=0.0).to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        share = np.where(total > 0, track / total * 100.0, np.nan)
    return pd.DataFrame(
        {
            "road_density_km_km2": (total / communes["area_km2"].to_numpy()).round(3),
            "track_share_pct": np.round(share, 2),
        }
    )


def commune_features(communes, cells, times, winter_admin, services, roads, method) -> pd.DataFrame:
    n = len(communes)
    w, c = cells["pop"].to_numpy(), cells["commune"].to_numpy()
    table = pd.DataFrame({"code_commune": communes["code_commune"].to_numpy()})

    for column, cls in (
        ("tt_admin_min_wmean", "admin"),
        ("tt_post_min_wmean", "post"),
        ("tt_health_min_wmean", "health"),
        ("tt_secondary_school_min_wmean", "school_secondary"),
        ("tt_city_min_wmean", "city"),
    ):
        table[column] = _by_commune(times[cls], w, c, n).round(2)

    public = np.min(np.vstack([times[k] for k in config.PUBLIC_CLASSES]), axis=0)
    table["pop_over_30min_any_public_pct"] = _share_over(public, w, c, n, 30).round(2)
    table["pop_over_60min_admin_pct"] = _share_over(times["admin"], w, c, n, 60).round(2)

    real = services[services["flag"].eq("observed")]
    pop = communes["pop_2024"].to_numpy(dtype="float64")
    n_public = (
        real[real["class"].isin(config.PUBLIC_CLASSES)]
        .groupby("code_commune").size().reindex(table["code_commune"], fill_value=0).to_numpy()
    )
    n_cyber = (
        real[real["class"].eq("internet_cafe")]
        .groupby("code_commune").size().reindex(table["code_commune"], fill_value=0).to_numpy()
    )
    table["services_per_10k"] = (n_public / pop * 1e4).round(3)
    table["internet_cafe_per_10k"] = (n_cyber / pop * 1e4).round(3)

    table = pd.concat([table, roads.reset_index(drop=True)], axis=1)
    table["tt_admin_min_wmean_winter"] = _by_commune(winter_admin, w, c, n).round(2)

    table["flag_tt_admin"] = method.reindex(table["code_commune"]).to_numpy()
    table["flag_services"] = np.where(n_public == 0, "low_sample", "observed")
    return table


def check_features(table: pd.DataFrame) -> dict:
    errors = {}
    times = [c for c in table.columns if c.startswith("tt_")]
    for column in times + ["road_density_km_km2", "services_per_10k", "internet_cafe_per_10k"]:
        if (table[column] < 0).any():
            errors[f"{column}_negative"] = float(table[column].min())
    worse = table["tt_admin_min_wmean_winter"] + 1e-6 < table["tt_admin_min_wmean"]
    if worse.any():
        errors["winter_faster"] = table.loc[worse, "code_commune"].tolist()
    region = float(table["tt_admin_min_wmean"].mean())
    if not 3 <= region <= 60:
        errors["admin_mean_implausible"] = round(float(region), 1)
    return errors


# --- optimisation inputs --------------------------------------------------

def optimisation_files(services, settlements, graph, snap, slope_at):
    sites = services[
        services["class"].isin(config.CANDIDATE_CLASSES) & services["flag"].eq("observed")
    ].copy()
    sites = sites.reset_index(drop=True)
    sites["site_id"] = [f"S{k:05d}" for k in range(len(sites))]
    site_node, _ = snap(sites.geometry.x, sites.geometry.y)
    candidates = sites[["site_id", "class", "code_commune", "name", "geometry"]]

    demand = settlements.reset_index(drop=True).copy()
    demand["demand_id"] = [f"D{k:05d}" for k in range(len(demand))]
    node, dist = snap(demand.geometry.x, demand.geometry.y)
    demand["node"] = node
    demand["walk_min"] = walk_minutes(dist, slope_at(demand.geometry.x, demand.geometry.y)).round(2)
    demand = demand[["demand_id", "site_id", "code_commune", "pop", "node", "walk_min", "geometry"]]
    demand = demand.rename(columns={"site_id": "cluster_id"})

    unique_nodes, site_to_unique = np.unique(site_node, return_inverse=True)
    rows = []
    walk = demand["walk_min"].to_numpy()
    for start in range(0, len(unique_nodes), CHUNK):
        block = unique_nodes[start:start + CHUNK]
        d = dijkstra(graph, directed=False, indices=block, limit=config.TT_LIMIT_MIN)
        d = d[:, demand["node"].to_numpy()] + walk[None, :]
        for k in range(len(block)):
            hit = np.nonzero(d[k] <= config.TT_LIMIT_MIN)[0]
            if len(hit):
                rows.append((start + k, hit, d[k, hit]))

    pieces = []
    for u, hit, minutes in rows:
        for s in np.nonzero(site_to_unique == u)[0]:
            pieces.append(
                pd.DataFrame(
                    {
                        "demand_id": demand["demand_id"].to_numpy()[hit],
                        "site_id": sites["site_id"].iat[s],
                        "minutes": minutes.round(2),
                    }
                )
            )
    matrix = pd.concat(pieces, ignore_index=True) if pieces else pd.DataFrame(
        columns=["demand_id", "site_id", "minutes"]
    )
    return candidates, demand, matrix


# --- run ------------------------------------------------------------------

def report(table, communes, method):
    print("\nhow each commune seat was located, by province")
    flagged = communes.assign(method=method.to_numpy())
    print(pd.crosstab(flagged["province"], flagged["method"], margins=True).to_string())
    print("\nfeature ranges")
    for column in table.columns:
        if column == "code_commune" or column.startswith("flag_"):
            continue
        s = table[column]
        print(f"  {column:32s} {s.min():8.2f} {s.median():8.2f} {s.max():8.2f}  nan {s.isna().sum()}")


def main(province: str | None = None):
    communes = gpd.read_file(config.PROCESSED / "communes_ref.gpkg").to_crs(config.CRS_METRIC)
    communes["code_commune"] = communes["code_commune"].astype(str)
    settlements = gpd.read_file(SETTLEMENTS).to_crs(config.CRS_METRIC)
    settlements["code_commune"] = settlements["code_commune"].astype(str)

    nodes, edges, pois = load_osm()
    services = assign_communes(dedupe_pois(classify_pois(pois)), communes)
    services, method, matched = locate_seats(services, communes, settlements, load_places())
    print("services per class:", services["class"].value_counts().to_dict())

    xy, graph, winter, edge_table, in_main = build_graph(nodes, edges)
    print(f"graph: {graph.shape[0]:,} nodes, {in_main.sum():,} in the main component")
    snap = Snapper(xy, in_main)

    with rasterio.open(SLOPE_30M) as src:
        slope = src.read(1).astype("float32")
        slope_transform = src.transform

    def slope_at(x, y):
        rows, cols = rasterio.transform.rowcol(slope_transform, np.asarray(x), np.asarray(y))
        rows, cols = np.asarray(rows), np.asarray(cols)
        out = np.full(len(rows), np.nan, dtype="float32")
        ok = (rows >= 0) & (rows < slope.shape[0]) & (cols >= 0) & (cols < slope.shape[1])
        out[ok] = slope[rows[ok], cols[ok]]
        return out

    cells = origins(communes)
    cell_node, cell_dist = snap(cells["x"], cells["y"])
    cell_walk = walk_minutes(cell_dist, slope_at(cells["x"], cells["y"]))
    print(f"origins: {len(cells):,} populated cells, {cells['pop'].sum():,.0f} inhabitants")

    targets = {
        cls: snap(group.geometry.x, group.geometry.y)[0]
        for cls, group in services.groupby("class")
    }
    cities = communes[(communes["is_urban"] == 1) & (communes["pop_2024"] >= config.CITY_MIN_POP)]
    centres = (
        settlements[settlements["code_commune"].isin(cities["code_commune"])]
        .sort_values("pop", ascending=False)
        .drop_duplicates("code_commune")
    )
    targets["city"] = snap(centres.geometry.x, centres.geometry.y)[0]

    times = {
        cls: nearest_times(graph, nodes_)[cell_node] + cell_walk
        for cls, nodes_ in targets.items()
        if cls != "admin"
    }
    for cls in config.PUBLIC_CLASSES:
        times.setdefault(cls, np.full(len(cells), np.inf))

    # administration: your own commune's seat, not the nearest one
    admin = services[services["class"].eq("admin")]
    position = pd.Series(np.arange(len(communes)), index=communes["code_commune"])
    seat_nodes = {
        int(position[code]): snap(group.geometry.x, group.geometry.y)[0]
        for code, group in admin.groupby("code_commune")
    }
    cell_commune = cells["commune"].to_numpy()
    n = len(communes)
    times["admin"] = own_seat_times(graph, seat_nodes, cell_node, cell_commune, n) + cell_walk
    winter_admin = own_seat_times(winter, seat_nodes, cell_node, cell_commune, n) + cell_walk

    roads = road_features(edge_table, communes)
    table = commune_features(communes, cells, times, winter_admin, services, roads, method)

    if province:
        subset = communes["province"].eq(province).to_numpy()
        if not subset.any():
            raise SystemExit(f"unknown province {province!r}: {sorted(communes['province'].unique())}")
        view = table[subset].assign(name=communes.loc[subset, "name_fr"].to_numpy())
        print(view.drop(columns=[c for c in view.columns if c.startswith("flag_")]).to_string(index=False))
        return table

    errors = check_features(table)
    if errors:
        raise SystemExit(f"accessibility features failed their checks: {errors}")

    services.to_file(SERVICES, driver="GPKG")
    seats = communes[["code_commune", "name_fr", "province"]].assign(method=method.to_numpy())
    seats = seats.merge(
        pd.DataFrame(matched.drop(columns="geometry")).rename(columns={"name": "osm_place"}),
        on="code_commune",
        how="left",
    )
    seats.to_csv(SEATS_CSV, index=False)
    out = save_processed(table, "accessibility_communes")
    print(f"wrote {SERVICES} and {out}")

    candidates, demand, matrix = optimisation_files(services, settlements, graph, snap, slope_at)
    candidates.to_file(CANDIDATES, driver="GPKG")
    demand.to_file(DEMAND, driver="GPKG")
    matrix.to_parquet(MATRIX, index=False)
    print(
        f"wrote {CANDIDATES} ({len(candidates)} sites), {DEMAND} ({len(demand)} points), "
        f"{MATRIX} ({len(matrix):,} pairs <= {config.TT_LIMIT_MIN} min)"
    )
    report(table, communes, method)
    return table


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--province", help="print the features of one province and stop")
    main(parser.parse_args().province)
