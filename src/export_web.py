"""Export the committed analysis outputs to the static website (docs/plan_website.md §3).

Reads only files in ``data/processed/`` through ``src/config.py`` paths and
writes small JSON / GeoJSON files to ``web/public/data/``. The site computes
nothing: every number it shows is written here.

Confidentiality: this module never reads the organizers' raw files nor the
git-ignored interim validation extracts, and no output carries a douar code
or coordinate. ``tests/test_export_web.py`` enforces both.

    python -m src.export_web            (make web-data)
"""
from __future__ import annotations

import ast
import gzip
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from shapely.ops import linemerge, polygonize, unary_union

from src import config, costs

OUT = config.WEB_DATA
# Written by src.validate_ivnc (PR #16); optional until that PR is merged.
IVNC_COMMUNE_VALIDATION = config.PROCESSED / "ivnc_validation_communes.csv"

AXES = ("A", "B", "C", "D")
AXIS_LABELS = {
    "A": "Réseau",
    "B": "Compétences",
    "C": "Conditions de vie",
    "D": "Enclavement",
}
ZONE_OF_LISA = {"HH": "vulnerable", "LL": "favorisee"}  # everything else: "aucune"
SITE_CLASS_FR = {
    "admin": "Administration",
    "post": "Poste",
    "youth_community": "Maison des jeunes",
    "library": "Bibliothèque",
    "school_any": "École",
}
STRATEGY_FR = {
    "mclp": "Notre choix",
    "largest_towns": "Grandes villes",
    "capitals": "Chefs-lieux",
    "random": "Au hasard",
}
STATUS_FR = {
    "observed": "observé",
    "estimated": "estimé",
    "estimated_place": "estimé",
    "estimated_cluster": "estimé",
    "low_sample": "faible échantillon",
}
# (column, flag column, French label, unit, decimals)
INDICATORS = (
    ("internet_use_est_pct", "flag_internet_use", "Habitants qui utilisent Internet", "%", 0),
    ("illiteracy_10p_pct", "flag_illiteracy_10p_pct", "Personnes de 10 ans et plus qui ne savent pas lire", "%", 0),
    ("comm_deprived_2024_pct", "flag_poverty", "Ménages sans moyens de communication", "%", 1),
    ("poverty_2024_pct", "flag_poverty", "Habitants pauvres", "%", 1),
    ("tt_health_min_wmean", "flag_tt_admin", "Centre de santé le plus proche", "min en voiture", 0),
    ("tt_admin_min_wmean", "flag_tt_admin", "Administration la plus proche", "min en voiture", 0),
    ("mobile_dl_mbps_wmed", "flag_mobile_speed", "Vitesse habituelle de l'Internet mobile", "Mbit/s", 1),
    ("no_electricity_pct", "flag_no_electricity_pct", "Logements sans électricité", "%", 1),
)
# The 21 indicators of the score (config.INDEX_INDICATORS), for « Pourquoi ce score ? »:
# column -> (French label, unit, decimals). The score itself comes from
# ivnc_indicators.csv (python -m src.index --indicators-only).
BREAKDOWN_FR = {
    "mobile_dl_mbps_wmed": ("Débit de l'Internet mobile", "Mbit/s", 1),
    "mobile_lat_ms_wmed": ("Temps de réponse du réseau mobile", "ms", 0),
    "fixed_dl_mbps_wmed": ("Débit de l'Internet fixe", "Mbit/s", 1),
    "mobile_tests_per_1000": ("Tests de débit mobile pour 1 000 habitants", "", 1),
    "internet_cafe_per_10k": ("Cybercafés pour 10 000 habitants", "", 2),
    "illiteracy_10p_f_pct": ("Femmes de 10 ans et plus qui ne savent pas lire", "%", 1),
    "primary_or_less_pct": ("Habitants allés au plus jusqu'au primaire", "%", 1),
    "reads_french_pct": ("Habitants qui lisent et écrivent le français", "%", 1),
    "pop_60p_pct": ("Habitants de 60 ans et plus", "%", 1),
    "unemployment_pct": ("Chômage", "%", 1),
    "activity_f_pct": ("Femmes qui travaillent ou cherchent un emploi", "%", 1),
    "no_running_water_pct": ("Logements sans eau courante", "%", 1),
    "wood_fuel_pct": ("Ménages qui cuisinent au bois", "%", 1),
    "establishments_per_1000": ("Commerces et entreprises pour 1 000 habitants", "", 1),
    "rural_smod_pop_pct": ("Habitants en zone rurale", "%", 1),
    "tt_admin_min_wmean": ("Trajet jusqu'au siège de la commune", "min", 0),
    "tt_health_min_wmean": ("Trajet jusqu'au centre de santé", "min", 0),
    "pop_over_30min_any_public_pct": ("Habitants à plus de 30 min de tout service public", "%", 1),
    "slope_wmean_deg": ("Pente moyenne du terrain habité", "°", 1),
    "dist_paved_road_km": ("Distance à la route goudronnée", "km", 1),
    "dispersed_douar_pop_pct": ("Habitants des douars dispersés", "%", 1),
}
VALIDATION_TARGETS_FR = {
    "comm_deprived_2024_pct": "Privation de communication (HCP, indépendante de l'indice)",
    "poverty_2024_pct": "Taux de pauvreté (HCP)",
    "mpi_2024": "Pauvreté multidimensionnelle (HCP)",
    "internet_use_est_pct": "Usage d'Internet (estimation)",
}
T_BUCKETS = tuple(config.OPT_T)  # reach.json stores the bucket index 0..3


# --- small helpers ----------------------------------------------------------
def round_pop(value) -> int | None:
    """Populations to the nearest hundred (DESIGN §1.4)."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return int(round(float(value) / 100.0) * 100)


def r1(value, digits: int = 1):
    if value is None or pd.isna(value):
        return None
    return round(float(value), digits)


def source_commit(root: Path = config.ROOT) -> str:
    """Current commit, read from .git directly (git is not in the image)."""
    git = root / ".git"
    try:
        if git.is_file():  # worktree: "gitdir: <path>"
            git = Path(git.read_text().split(":", 1)[1].strip())
        head = (git / "HEAD").read_text().strip()
        if not head.startswith("ref:"):
            return head[:7]
        ref = head.split(" ", 1)[1]
        for base in (git, git.parent.parent if git.parent.name == "worktrees" else git):
            path = base / ref
            if path.exists():
                return path.read_text().strip()[:7]
        packed = (git / "packed-refs")
        if not packed.exists() and git.parent.name == "worktrees":
            packed = git.parent.parent / "packed-refs"
        for line in packed.read_text().splitlines():
            if line.endswith(" " + ref):
                return line[:7]
    except (OSError, IndexError):
        pass
    return "unknown"


def stamp() -> dict:
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_commit": source_commit(),
    }


def write_json(name: str, payload, out: Path = OUT) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    path = out / name
    path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
        encoding="utf-8",
    )
    return path


def _round_coords(geom, digits: int = 5):
    return shapely.transform(geom, lambda xy: np.round(xy, digits))


# --- geometry ---------------------------------------------------------------
def simplify_coverage(gdf: gpd.GeoDataFrame, tolerance: float) -> gpd.GeoDataFrame:
    """Simplify shared borders once, so neighbours stay glued (no slivers).

    The commune borders are merged into one line network, each line is
    simplified (its end points, the junctions, never move), the network is
    re-polygonised and every face goes back to the commune it overlaps most.
    Works with shapely 2.0 (``coverage_simplify`` needs 2.1).
    """
    lines = linemerge(unary_union([geom.boundary for geom in gdf.geometry]))
    parts = getattr(lines, "geoms", [lines])
    simplified = unary_union([part.simplify(tolerance) for part in parts])
    faces = gpd.GeoDataFrame(geometry=list(polygonize(simplified)), crs=gdf.crs)
    faces = faces[faces.area > 0]
    inter = gpd.overlay(
        faces.reset_index(names="face"), gdf[["code_commune", "geometry"]],
        how="intersection", keep_geom_type=True,
    )
    inter["a"] = inter.area
    owner = inter.sort_values("a").drop_duplicates("face", keep="last").set_index("face")
    faces["code_commune"] = owner["code_commune"]
    faces = faces.dropna(subset=["code_commune"])
    out = faces.dissolve(by="code_commune").reset_index()
    missing = set(gdf["code_commune"]) - set(out["code_commune"])
    if missing:  # a commune lost every face (should not happen at 100 m)
        extra = gdf[gdf["code_commune"].isin(missing)].copy()
        extra["geometry"] = extra.simplify(tolerance)
        out = pd.concat([out, extra[["code_commune", "geometry"]]], ignore_index=True)
    out["geometry"] = out.geometry.make_valid()
    return gpd.GeoDataFrame(out, geometry="geometry", crs=gdf.crs)


def communes_geojson(features_gpkg: Path = config.FEATURES_GPKG) -> dict:
    gdf = gpd.read_file(features_gpkg)[["code_commune", "name_fr", "province", "geometry"]]
    gdf["code_commune"] = gdf["code_commune"].astype(str)
    simple = simplify_coverage(gdf, config.WEB_SIMPLIFY_M).to_crs(config.CRS_WGS84)
    simple["geometry"] = [_round_coords(g) for g in simple.geometry]
    simple = simple.rename(columns={"code_commune": "code"}).sort_values("code")
    geo = json.loads(simple[["code", "geometry"]].to_json(drop_id=True))
    provinces = gdf.dissolve(by="province").reset_index()
    provinces["geometry"] = provinces.simplify(config.WEB_SIMPLIFY_M * 2)
    provinces = provinces.to_crs(config.CRS_WGS84)
    provinces["geometry"] = [_round_coords(g.boundary) for g in provinces.geometry]
    geo["provinces"] = json.loads(provinces[["province", "geometry"]].to_json(drop_id=True))
    return geo


# --- communes ---------------------------------------------------------------
def load_communes() -> pd.DataFrame:
    read = lambda p: pd.read_csv(p, dtype={"code_commune": str})  # noqa: E731
    ivnc = read(config.IVNC_OUT)
    typ = read(config.TYPOLOGY_OUT)
    hot = read(config.HOTSPOTS_OUT)[["code_commune", "lisa_class"]]
    feat = read(config.FEATURES_CSV)
    keep = ["code_commune", "name_fr"] + [
        c for c in feat.columns
        if c.startswith(("flag_",)) or c in {i[0] for i in INDICATORS}
        or c in {"comm_deprived_2014_pct", "poverty_2014_pct"}
    ]
    frame = (
        ivnc.merge(typ, on="code_commune", how="left", validate="1:1")
        .merge(hot, on="code_commune", how="left", validate="1:1")
        .merge(feat[list(dict.fromkeys(keep))], on="code_commune", how="left", validate="1:1")
    )
    if len(frame) != config.N_COMMUNES:
        raise ValueError(f"expected {config.N_COMMUNES} communes, got {len(frame)}")
    return frame


def indicator_list(row: pd.Series) -> list[dict]:
    out = []
    for key, flag, label, unit, digits in INDICATORS:
        value = row.get(key)
        status = STATUS_FR.get(str(row.get(flag)), None)
        if value is None or pd.isna(value) or status is None:
            continue
        out.append({
            "key": key, "label_fr": label, "value": r1(value, digits),
            "unit": unit, "status": status,
        })
    return out


def breakdown_by_commune(path: Path = config.IVNC_INDICATORS_OUT) -> dict[str, dict]:
    """code -> {axis: [indicator, ...]}: raw value, score 0-100, weight and rank (1 = most fragile)."""
    if not path.exists():
        return {}
    detail = pd.read_csv(path, dtype={"code_commune": str})
    detail["rank"] = detail.groupby("indicator")["score"].rank(ascending=False, method="min")
    order = {c: i for i, c in enumerate(BREAKDOWN_FR)}
    detail = detail.assign(_order=detail["indicator"].map(order)).sort_values(["code_commune", "_order"])
    out: dict[str, dict] = {}
    for row in detail.itertuples(index=False):
        label, unit, digits = BREAKDOWN_FR[row.indicator]
        missing = pd.isna(row.score)
        out.setdefault(row.code_commune, {a: [] for a in AXES})[row.axis].append({
            "key": row.indicator,
            "label_fr": label,
            "value": None if pd.isna(row.value) else r1(row.value, digits),
            "unit": unit,
            "score": None if missing else r1(row.score * 100, 0),
            "weight": float(row.weight),
            "rank": None if missing else int(row.rank),
        })
    return out


def communes_records(frame: pd.DataFrame) -> list[dict]:
    breakdown = breakdown_by_commune()
    records = []
    for _, row in frame.sort_values("rank").iterrows():
        axes = {a: r1(row[f"axis_{a}"], 3) for a in AXES}
        weakest = max(AXES, key=lambda a: -1 if axes[a] is None else axes[a])
        records.append({
            "code": row["code_commune"],
            "name": row["name_fr"],
            "province": row["province"],
            "pop": round_pop(row["pop_2024"]),
            "is_rural": bool(row["is_rural"]),
            "ivnc": r1(row["ivnc"]),
            "ivnc_class": int(row["ivnc_class"]),
            "rank": int(row["rank"]),
            "rank_p05": int(row["rank_p05"]),
            "rank_p95": int(row["rank_p95"]),
            "top20_probability": r1(row["top20_probability"], 2),
            "robust_top20": bool(row["robust_top20"]),
            "axes": axes,
            "weakest_axis": weakest,
            "type": int(row["type"]),
            "type_label": row["type_label"],
            "transitional": bool(row["transitional"]),
            "zone": ZONE_OF_LISA.get(row["lisa_class"], "aucune"),
            "indicators": indicator_list(row),
            **({"breakdown": breakdown[row["code_commune"]]} if row["code_commune"] in breakdown else {}),
            "history": {
                "comm_deprived_2014": r1(row.get("comm_deprived_2014_pct")),
                "comm_deprived_2024": r1(row.get("comm_deprived_2024_pct")),
                "poverty_2014": r1(row.get("poverty_2014_pct")),
                "poverty_2024": r1(row.get("poverty_2024_pct")),
            },
        })
    return records


def types_records(path: Path = config.TYPOLOGY_PROFILES_OUT) -> list[dict]:
    prof = pd.read_csv(path)
    return [{
        "type": int(r["type"]),
        "label": r["type_label"],
        "policy": r["policy"],
        "n_communes": int(r["n_communes"]),
        "population": round_pop(r["population"]),
        "mean_ivnc": r1(r["mean_ivnc"]),
        "axes": {a: r1(r[f"axis_{a}"], 3) for a in AXES},
        "province_main": r["province_main"],
        "provinces": r["provinces"],
    } for _, r in prof.sort_values("type").iterrows()]


# --- simulator --------------------------------------------------------------
def simulator_payload(results: pd.DataFrame) -> dict:
    """``scenarios[candidates][T][weighting][strategy]`` -> arrays indexed by N-1.

    ``site_ids`` are kept for the optimised strategy only: the map shows our
    choice; the naive rules appear as bars.
    """
    scenarios: dict = {}
    n_max = int(results["N"].max())
    for (cand, T, w, strat), g in results.groupby(["candidates", "T", "weighting", "strategy"]):
        g = g.sort_values("N")
        if list(g["N"]) != list(range(1, n_max + 1)):
            raise ValueError(f"{cand}/{T}/{w}/{strat}: N is not 1..{n_max}")
        entry = {
            "covered_pop": [round_pop(v) for v in g["covered_pop"]],
            "covered_vulnerable_pop": [round_pop(v) for v in g["covered_vulnerable_pop"]],
            "coverage_pct": [r1(v) for v in g["coverage_pct"]],
            "coverage_pct_pop": [r1(v) for v in g["coverage_pct_pop"]],
        }
        if strat == "mclp":
            entry["site_ids"] = [sorted(map(str, ids)) for ids in g["site_ids"]]
        scenarios.setdefault(cand, {}).setdefault(str(int(T)), {}).setdefault(w, {})[strat] = entry
    return {
        "n_max": n_max,
        "T_values": sorted(int(t) for t in results["T"].unique()),
        "strategies": STRATEGY_FR,
        "default": {"candidates": "restricted", "T": config.OPT_T_MAIN,
                    "weighting": config.OPT_MAIN_WEIGHTING, "N": 10},
        "scenarios": scenarios,
    }


def used_site_ids(sim: dict) -> list[str]:
    ids = set()
    for by_t in sim["scenarios"].values():
        for by_w in by_t.values():
            for by_s in by_w.values():
                for row in by_s["mclp"]["site_ids"]:
                    ids.update(row)
    return sorted(ids)


def sites_geojson(site_ids: list[str], names: dict[str, str]) -> dict:
    sites = gpd.read_file(config.CANDIDATE_SITES)
    sites = sites[sites["site_id"].isin(site_ids)].to_crs(config.CRS_WGS84)
    feats = []
    for _, s in sites.sort_values("site_id").iterrows():
        cls = SITE_CLASS_FR.get(s["class"], s["class"])
        name = s["name"] if isinstance(s["name"], str) and s["name"].strip() else None
        commune = names.get(str(s["code_commune"]), "")
        feats.append({
            "type": "Feature",
            "geometry": {"type": "Point",
                         "coordinates": [round(s.geometry.x, 5), round(s.geometry.y, 5)]},
            "properties": {
                "site_id": s["site_id"], "class": cls,
                "name": name or f"{cls} — {commune}",
                "code_commune": str(s["code_commune"]), "commune": commune,
            },
        })
    return {"type": "FeatureCollection", "features": feats}


def demand_geojson(demand: gpd.GeoDataFrame) -> dict:
    d = demand.to_crs(config.CRS_WGS84)
    feats = [{
        "type": "Feature",
        "geometry": {"type": "Point",
                     "coordinates": [round(p.geometry.x, 4), round(p.geometry.y, 4)]},
        "properties": {"i": i, "pop": int(round(float(p["pop"]) / 10.0) * 10),
                       "code_commune": str(p["code_commune"])},
    } for i, (_, p) in enumerate(d.iterrows())]
    return {"type": "FeatureCollection", "features": feats}


def reach_payload(matrix: pd.DataFrame, demand_ids: list[str], site_ids: list[str]) -> dict:
    """For each site: demand indices it reaches and the smallest T bucket.

    ``t[k]`` is the index in ``T_values`` of the smallest T with
    ``minutes <= T`` (same rule as ``optimize.reach_sets``).
    """
    index = {d: i for i, d in enumerate(demand_ids)}
    m = matrix[matrix["site_id"].isin(site_ids) & (matrix["minutes"] <= max(T_BUCKETS))].copy()
    m["bucket"] = np.searchsorted(np.asarray(T_BUCKETS, dtype=float), m["minutes"].to_numpy(), side="left")
    m["d"] = m["demand_id"].map(index)
    m = m.dropna(subset=["d"]).sort_values(["site_id", "d"])
    sites = {
        sid: {"d": g["d"].astype(int).tolist(), "t": g["bucket"].astype(int).tolist()}
        for sid, g in m.groupby("site_id")
    }
    for sid in site_ids:
        sites.setdefault(sid, {"d": [], "t": []})
    return {"T_values": list(T_BUCKETS), "sites": sites}


def pmedian_payload(path: Path = config.PMEDIAN_OUT) -> dict:
    """The second objective: p-median networks, with both metrics side by side."""
    frame = pd.read_csv(path)
    rows = []
    for _, r in frame.iterrows():
        rows.append({
            "weighting": str(r["weighting"]),
            "N": int(r["N"]),
            "mean_min": r1(r["mean_min"]),
            "mean_min_reached": r1(r["mean_min_reached"]),
            "coverage15_pop_pct": r1(r["coverage15_pop_pct"]),
            "coverage15_weight_pct": r1(r["coverage15_weight_pct"]),
            "mclp_mean_min": r1(r["mclp_mean_min"]),
            "mclp_mean_min_reached": r1(r["mclp_mean_min_reached"]),
            "mean_min_common": r1(r["mean_min_common"]),
            "mclp_mean_min_common": r1(r["mclp_mean_min_common"]),
            "common_pop_pct": r1(r["common_pop_pct"]),
            "mclp_coverage15_pop_pct": r1(r["mclp_coverage15_pop_pct"]),
            "shared_with_mclp": int(r["shared_with_mclp"]),
            "site_ids": sorted(map(str, ast.literal_eval(r["site_ids"]))),
        })
    return {"rows": rows}


def lscp_payload(path: Path = config.LSCP_RESULTS) -> list[dict]:
    t = pd.read_csv(path)
    return [{
        "candidates": r["candidates"], "T": int(r["T"]), "weighting": r["weighting"],
        "n_sites_100pct": int(r["n_sites_100pct"]), "n_sites_99pct": int(r["n_sites_99pct"]),
        "coverable_pct_pop": r1(r["coverable_pct_pop"]),
    } for _, r in t.iterrows()]


# --- headline numbers -------------------------------------------------------
def weighted_mean(values: pd.Series, weights: pd.Series) -> float:
    ok = values.notna() & weights.notna()
    return float(np.average(values[ok], weights=weights[ok]))


def kpis_payload(frame: pd.DataFrame, features: pd.DataFrame) -> dict:
    top = frame[frame["ivnc_class"] == frame["ivnc_class"].max()]
    by_prov = frame.groupby("province").apply(
        lambda g: weighted_mean(g["ivnc"], g["pop_2024"]), include_groups=False
    ).sort_values()
    gap = features["internet_gender_gap_est_pts"].abs()
    classes = [{
        "class": int(c), "min": r1(g["ivnc"].min()), "max": r1(g["ivnc"].max()),
        "n": int(len(g)), "color": config.VULN_PALETTE[int(c) - 1],
    } for c, g in frame.groupby("ivnc_class")]
    return {
        "n_communes": int(len(frame)),
        "population": round_pop(frame["pop_2024"].sum()),
        "high_vuln_communes": int(len(top)),
        "high_vuln_population": round_pop(top["pop_2024"].sum()),
        "province_most": {"name": by_prov.index[-1], "ivnc": r1(by_prov.iloc[-1])},
        "province_least": {"name": by_prov.index[0], "ivnc": r1(by_prov.iloc[0])},
        "province_gap": r1(by_prov.iloc[-1] - by_prov.iloc[0]),
        "provinces": [{"name": p, "ivnc": r1(v)} for p, v in by_prov.items()],
        "gender_gap_pts": r1(weighted_mean(gap, features["pop_2024"])),
        "gender_gap_status": "estimé",
        "ivnc_classes": classes,
        "palette": config.VULN_PALETTE,
        "axis_labels": AXIS_LABELS,
        "source_line": config.SOURCE_LINE,
        "bbox": list(config.TTA_BBOX),
    }


def validation_payload(frame: pd.DataFrame) -> dict:
    points = [{
        "code": r["code_commune"], "name": r["name_fr"], "ivnc": r1(r["ivnc"]),
        "poverty_2024": r1(r.get("poverty_2024_pct")),
        "comm_deprived_2024": r1(r.get("comm_deprived_2024_pct")),
        "is_rural": bool(r["is_rural"]),
    } for _, r in frame.sort_values("code_commune").iterrows()]
    correlations = []
    if IVNC_COMMUNE_VALIDATION.exists():
        v = pd.read_csv(IVNC_COMMUNE_VALIDATION)
        correlations = [{
            "target": r["target"], "label_fr": VALIDATION_TARGETS_FR.get(r["target"], r["target"]),
            "group": r["group"], "n": int(r["n"]), "spearman": r1(r["spearman"], 2),
            "ci_low": r1(r["ci_low"], 2), "ci_high": r1(r["ci_high"], 2),
            "independent": bool(r["independent"]), "agrees": bool(r["agrees"]),
        } for _, r in v.iterrows()]
    provincial, provincial_rho = [], None
    if config.PROCESSED.joinpath("ivnc_validation.csv").exists():
        p = pd.read_csv(config.PROCESSED / "ivnc_validation.csv")
        provincial = [{
            "province": r["province"], "ivnc": r1(r["ivnc_weighted"]),
            "internet_pct": r1(r["hcp_internet_rate_pct"]),
        } for _, r in p.iterrows()]
        if len(p):
            provincial_rho = r1(p["spearman_rho"].iloc[0], 2)
    return {
        "points": points,
        "correlations": correlations,
        "provincial": provincial,
        "provincial_spearman": provincial_rho,
    }


FIXTURES = config.ROOT / "web" / "src" / "data" / "__fixtures__" / "spot_cases.json"
SPOT_CASES = (("restricted", 30, "population", 20), ("restricted", 15, "population", 5))


def spot_cases(results: pd.DataFrame) -> list[dict]:
    """Vitest fixtures read straight from the parquet (plan_website.md §8)."""
    out = []
    for cand, T, w, N in SPOT_CASES:
        rows = results[(results["candidates"] == cand) & (results["T"] == T)
                       & (results["weighting"] == w) & (results["N"] == N)].set_index("strategy")
        naive = {s: round_pop(rows.loc[s, "covered_pop"]) for s in ("largest_towns", "capitals", "random")}
        best = max(naive, key=naive.get)
        ours = round_pop(rows.loc["mclp", "covered_pop"])
        out.append({"candidates": cand, "T": T, "weighting": w, "N": N, "covered_pop": ours,
                    "gain": ours - naive[best], "best_naive": best})
    return out


# --- offline relief (plan_website.md §9) -------------------------------------
HILLSHADE_PNG = config.ROOT / "web" / "public" / "hillshade_tta.png"
HILLSHADE_RES_DEG = 0.0015  # ~150 m: enough for the regional view, ~1 MB


def hillshade_png(path: Path = HILLSHADE_PNG) -> dict:
    """Shaded relief of the TTA box as a transparent PNG, for the offline demo.

    Needs the raw Copernicus tiles (``make data``), so it is a separate step:
    ``python -m src.export_web --hillshade``. The PNG is committed.
    """
    import rasterio
    from PIL import Image
    from rasterio.merge import merge

    tiles = sorted(config.DEM_DIR.glob("*.tif"))
    if not tiles:
        raise SystemExit(f"no DEM tiles in {config.DEM_DIR}: run `make data` first")
    w, s, e, n = config.TTA_BBOX
    sources = [rasterio.open(t) for t in tiles]
    try:
        dem, _ = merge(sources, bounds=(w, s, e, n), res=HILLSHADE_RES_DEG, nodata=np.nan)
    finally:
        for src in sources:
            src.close()
    z = dem[0].astype("float64")
    z[(z < config.DEM_NODATA_THRESHOLD) | np.isnan(z)] = 0.0
    lat = np.deg2rad((s + n) / 2)
    dy = HILLSHADE_RES_DEG * 111_320.0
    dx = dy * np.cos(lat)
    gy, gx = np.gradient(z, dy, dx)
    slope = np.arctan(1.5 * np.hypot(gx, gy))           # 1.5: same exaggeration as the 3D map
    aspect = np.arctan2(-gx, gy)
    azimuth, altitude = np.deg2rad(315.0), np.deg2rad(45.0)
    shade = (np.sin(altitude) * np.cos(slope)
             + np.cos(altitude) * np.sin(slope) * np.cos(azimuth - aspect))
    shade = np.clip(shade, 0, 1)
    alpha = np.clip((0.70 - shade) * 1.9, 0, 0.75)      # shadows only; flat land stays clear
    rgba = np.zeros(z.shape + (4,), dtype=np.uint8)
    rgba[..., :3] = (59, 58, 54)
    rgba[..., 3] = (alpha * 255).astype(np.uint8)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba).save(path, optimize=True)
    print(f"wrote {path}  {path.stat().st_size/1024:.0f} KB  {rgba.shape[1]}x{rgba.shape[0]}")
    return {"bounds": [w, s, e, n]}


# --- driver -----------------------------------------------------------------
def gz_size(path: Path) -> int:
    return len(gzip.compress(path.read_bytes(), compresslevel=9))


def main(out: Path = OUT) -> dict[str, int]:
    meta = stamp()
    frame = load_communes()
    features = pd.read_csv(config.FEATURES_CSV, dtype={"code_commune": str})
    names = dict(zip(frame["code_commune"], frame["name_fr"]))

    results = pd.read_parquet(config.OPT_RESULTS)
    sim = simulator_payload(results)
    pmedian = pmedian_payload() if config.PMEDIAN_OUT.exists() else None
    site_ids = used_site_ids(sim)
    if pmedian:
        site_ids = sorted({*site_ids, *(s for row in pmedian["rows"] for s in row["site_ids"])})
    demand = gpd.read_file(config.DEMAND_POINTS)
    demand_ids = demand["demand_id"].astype(str).tolist()
    matrix = pd.read_parquet(config.TRAVEL_MATRIX)

    files = {
        "communes.geojson": communes_geojson() | meta,
        "communes.json": {"communes": communes_records(frame)} | meta,
        "types.json": {"types": types_records()} | meta,
        "simulator.json": sim | meta,
        "sites.geojson": sites_geojson(site_ids, names) | meta,
        "reach.json": reach_payload(matrix, demand_ids, site_ids) | meta,
        "demand.geojson": demand_geojson(demand) | meta,
        "lscp.json": {"lscp": lscp_payload()} | meta,
        "kpis.json": kpis_payload(frame, features) | meta,
        "validation.json": validation_payload(frame) | meta,
        "costs.json": costs.costs_payload() | meta,
    }
    if pmedian:
        files["pmedian.json"] = pmedian | meta
    sizes = {}
    for name, payload in files.items():
        path = write_json(name, payload, out)
        sizes[name] = gz_size(path)
        print(f"wrote {path}  {path.stat().st_size/1024:7.1f} KB"
              f"  ({sizes[name]/1024:.1f} KB gz)")
    if out == OUT:
        FIXTURES.parent.mkdir(parents=True, exist_ok=True)
        FIXTURES.write_text(json.dumps(spot_cases(results), indent=2) + chr(10), encoding="utf-8")
        print(f"wrote {FIXTURES}")
    if pmedian:
        target = out / "pmedian_results.csv"
        target.write_bytes(config.PMEDIAN_OUT.read_bytes())
        sizes[target.name] = gz_size(target)
        print(f"wrote {target}  {target.stat().st_size/1024:7.1f} KB")
    total = sum(sizes.values())
    print(f"total {total/1024:.0f} KB gzipped (budget {config.WEB_BUDGET_GZIP_BYTES/1024:.0f} KB)")
    if total > config.WEB_BUDGET_GZIP_BYTES:
        raise SystemExit("web export over budget")
    return sizes


if __name__ == "__main__":
    import sys

    if "--hillshade" in sys.argv[1:]:
        hillshade_png()
    else:
        main()
