"""Commune reference table: HCP identity joined to OSM geometry by name.

The HCP census gives the statistical identity of a commune (code, names,
province, population); the OSM extract gives its polygon. OSM carries no HCP
code, so the two are joined on normalised names, with six hand-checked pairs in
``data/crosswalks/osm_hcp_communes.csv``.

Outputs
-------
data/interim/hcp_communes_2024.csv    the 146 HCP rows, cleaned
data/processed/communes_ref.gpkg      one row per commune, EPSG:32630
"""
from __future__ import annotations

import re
import urllib.request

import geopandas as gpd
import openpyxl
import pandas as pd
from rapidfuzz import fuzz, process

from src import config
from src.utils import norm

HCP_SHEET = "Population"
HCP_URBAN_SHEET = "Population_Urbaine"
HCP_RURAL_SHEET = "Population_Rurale"
REGION_PREFIX = "Région de Tanger"

COMMUNE_PREFIX = re.compile(r"^Commune\s+d[eu']\s*", re.IGNORECASE)
PROVINCE_PREFIX = re.compile(r"^(?:Préfecture|Province)\s+d[eu']\s*", re.IGNORECASE)
FOOTNOTE_MARK = re.compile(r"\*+$")
_ARABIC = re.compile(r"[\u0600-\u06FF][\u0600-\u06FF\s]*")

MIN_SCORE = 85.0
NOT_APPLICABLE = "…"  # "n'ayant pas lieu de figurer": no population in this milieu
OUT_NAME = "communes_ref"


# --- source parsing --------------------------------------------------------

def download(force: bool = False):
    """Fetch the HCP RGPH 2024 workbook if it is not on disk yet."""
    path = config.HCP_XLSX
    if path.exists() and not force:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"downloading {config.POP_XLSX_URL}")
    with urllib.request.urlopen(config.POP_XLSX_URL, timeout=180) as src, path.open("wb") as dst:
        dst.write(src.read())
    print(f"  -> {path} ({path.stat().st_size / 1e6:.1f} MB)")
    return path


def _code(value) -> str:
    """HCP geographic code as text: the workbook stores it as a number."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    if isinstance(value, float):
        value = int(value)
    return re.sub(r"\s+", "", str(value))


def _count(value) -> int:
    """Population cell -> int. '…' means the milieu does not apply."""
    if value is None:
        return 0
    if isinstance(value, str):
        text = value.strip()
        if text in (NOT_APPLICABLE, ""):
            return 0
        raise ValueError(f"unexpected population cell {value!r}")
    return int(round(float(value)))


def _region_rows(ws) -> list[tuple]:
    """Rows of the Tanger-Tetouan-Al Hoceima block, header excluded.

    The sheet is a hierarchy written top to bottom (region, province, cercle,
    commune, arrondissement). The block ends at the next region.
    """
    rows = [r for r in ws.iter_rows(min_row=4, max_col=4, values_only=True) if r[1]]
    start = next(
        (i for i, r in enumerate(rows) if str(r[1]).startswith(REGION_PREFIX)), None
    )
    if start is None:
        raise ValueError(f"region {REGION_PREFIX!r} not found in sheet {ws.title!r}")
    end = next(
        (i for i, r in enumerate(rows[start + 1 :], start + 1) if str(r[1]).startswith("Région")),
        len(rows),
    )
    return rows[start:end]


def _milieu_totals(ws) -> dict[str, int]:
    """code -> population legal, for commune rows only."""
    return {
        _code(r[0]): _count(r[2])
        for r in _region_rows(ws)
        if str(r[1]).startswith("Commune")
    }


def read_hcp_communes(path=None) -> pd.DataFrame:
    """The 146 TTA communes as the HCP publishes them.

    Drops region, prefecture, province, cercle and arrondissement rows; Tanger
    therefore appears once, as a commune.
    """
    path = path or config.HCP_XLSX
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)

    urban = _milieu_totals(wb[HCP_URBAN_SHEET])
    rural = _milieu_totals(wb[HCP_RURAL_SHEET])

    rows = []
    province = province_code = None
    for code, label, pop, *_ in _region_rows(wb[HCP_SHEET]):
        label = FOOTNOTE_MARK.sub("", str(label).strip())
        if label.startswith(("Préfecture", "Province")):
            province_code = _code(code)
            province = PROVINCE_PREFIX.sub("", label)
        elif label.startswith("Commune"):
            code = _code(code)
            rows.append(
                {
                    "code_commune": code,
                    "name_hcp": COMMUNE_PREFIX.sub("", label).strip(),
                    "province": province,
                    "province_code": province_code,
                    "pop_2024": _count(pop),
                    "pop_urban": urban.get(code, 0),
                    "pop_rural": rural.get(code, 0),
                }
            )
    wb.close()

    df = pd.DataFrame(rows)
    df["name_fr"] = df["name_hcp"]
    df["pop_urban_pct"] = (
        100 * df["pop_urban"] / df["pop_2024"].where(df["pop_2024"] > 0)
    ).round(2)
    df["is_urban"] = df["pop_urban_pct"].fillna(0) >= 50
    return df


# --- name matching ---------------------------------------------------------

def read_crosswalk(path=None) -> dict[str, str]:
    """hcp_code -> osm_name for the pairs that fuzzy matching cannot decide."""
    path = path or config.CROSSWALK_COMMUNES
    if not path.exists():
        return {}
    df = pd.read_csv(path, dtype=str).fillna("")
    return dict(zip(df["hcp_code"], df["osm_name"]))


def match_names(communes: pd.DataFrame, osm: gpd.GeoDataFrame) -> pd.DataFrame:
    """Attach one OSM polygon per commune, globally rather than per province.

    The OSM layer has no province column, so the "within each province" rule of
    the layer-1 plan is not available; the crosswalk covers the known failures.
    """
    keys = osm["name_fr"].map(norm).tolist()
    crosswalk = read_crosswalk()

    chosen, scores, methods = [], [], []
    for code, name in zip(communes["code_commune"], communes["name_hcp"]):
        key = norm(name)
        best = process.extractOne(key, keys, scorer=fuzz.WRatio)
        idx, score = best[2], float(best[1])
        if code in crosswalk:
            osm_name = crosswalk[code]
            hit = osm.index[osm["name_fr"] == osm_name]
            if len(hit) != 1:
                raise KeyError(f"crosswalk osm_name {osm_name!r} not found in the OSM layer")
            idx = hit[0]
            score = float(process.extractOne(key, [norm(osm_name)], scorer=fuzz.WRatio)[1])
            method = "manual"
        else:
            osm_name = osm["name_fr"].iloc[idx]
            method = "auto"
        chosen.append(osm_name)
        scores.append(round(score, 1))
        methods.append(method)

    out = communes.copy()
    out["name_osm"] = chosen
    out["match_score"] = scores
    out["match_method"] = methods
    return out


def _arabic_name(raw) -> str:
    """Arabic part of the OSM ``name`` field, which mixes Latin and Arabic."""
    hit = _ARABIC.search(str(raw)) if raw is not None else None
    return hit.group(0).strip() if hit else ""


# --- assembly and checks ---------------------------------------------------

def build_reference() -> gpd.GeoDataFrame:
    communes = read_hcp_communes()
    interpolated = communes["pop_urban"] + communes["pop_rural"]
    off = (interpolated - communes["pop_2024"]).abs() > 0.5
    if off.any():
        raise ValueError(
            "population urbaine + rurale differs from the total for "
            f"{int(off.sum())} communes: {communes.loc[off, 'name_hcp'].tolist()[:5]}"
        )

    osm = gpd.read_file(config.OSM_COMMUNES).to_crs(config.CRS_METRIC)
    matched = match_names(communes, osm)

    lookup = osm.set_index("name_fr")
    geometries = [lookup.loc[name, "geometry"] for name in matched["name_osm"]]
    ref = gpd.GeoDataFrame(matched, geometry=geometries, crs=config.CRS_METRIC)

    ref["name_ar"] = [
        _arabic_name(lookup.loc[name, "name"]) for name in ref["name_osm"]
    ]
    ref["area_km2"] = (ref.area / 1e6).round(4)
    ref["geometry"] = ref.geometry.make_valid()

    columns = [
        "code_commune",
        "name_fr",
        "name_ar",
        "name_hcp",
        "name_osm",
        "province",
        "province_code",
        "is_urban",
        "pop_urban_pct",
        "pop_2024",
        "area_km2",
        "match_score",
        "match_method",
        "geometry",
    ]
    return ref[columns].sort_values("code_commune").reset_index(drop=True)


def check_reference(ref: gpd.GeoDataFrame, verbose: bool = True) -> dict:
    """Raise on anything that would poison the downstream joins."""
    errors = {}

    if len(ref) != config.N_COMMUNES:
        errors["n_rows"] = len(ref)
    if ref["code_commune"].isna().any() or (ref["code_commune"] == "").any():
        errors["code_null"] = int((ref["code_commune"] == "").sum())
    duplicated = ref["code_commune"][ref["code_commune"].duplicated()].tolist()
    if duplicated:
        errors["code_duplicated"] = duplicated
    reused = ref["name_osm"][ref["name_osm"].duplicated()].tolist()
    if reused:
        errors["polygon_reused"] = reused

    total_pop = int(ref["pop_2024"].sum())
    if total_pop != config.POP_TOTAL_TTA:
        errors["pop_total"] = total_pop

    total_area = float(ref["area_km2"].sum())
    if abs(total_area - config.AREA_TTA_KM2) > 0.01 * config.AREA_TTA_KM2:
        errors["area_total"] = round(total_area, 1)

    overlap = total_area - ref.geometry.union_all().area / 1e6
    if overlap > 0.001 * total_area:
        errors["overlap_km2"] = round(overlap, 2)

    if ref.crs is None or ref.crs.to_string() != config.CRS_METRIC:
        errors["crs"] = None if ref.crs is None else ref.crs.to_string()
    if (~ref.geometry.is_valid).any():
        errors["invalid_geometry"] = int((~ref.geometry.is_valid).sum())

    manual = int((ref["match_method"] == "manual").sum())
    low = ref.loc[ref["match_method"] == "auto", "match_score"] < MIN_SCORE
    if low.any():
        errors["score_below_threshold"] = ref.loc[low, "name_hcp"].tolist()
    if manual != len(read_crosswalk()):
        errors["manual_rows"] = manual

    if verbose:
        print(f"rows           {len(ref)}")
        print(f"population     {total_pop:,} (expected {config.POP_TOTAL_TTA:,})")
        print(f"area           {total_area:,.1f} km2 (expected {config.AREA_TTA_KM2:,})")
        print(f"overlap        {overlap:.3f} km2")
        print(f"matches        {len(ref) - manual} auto + {manual} manual")
        print(f"score          min {ref['match_score'].min():.1f} / median {ref['match_score'].median():.1f}")
        print("provinces      " + ", ".join(
            f"{k} {v}" for k, v in ref["province"].value_counts().sort_index().items()
        ))
    return errors


def save_reference(ref: gpd.GeoDataFrame):
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    out = config.PROCESSED / f"{OUT_NAME}.gpkg"
    ref.to_file(out, driver="GPKG")
    return out


def main():
    download()
    communes = read_hcp_communes()
    config.INTERIM.mkdir(parents=True, exist_ok=True)
    interim = config.INTERIM / "hcp_communes_2024.csv"
    communes.drop(columns=["pop_urban", "pop_rural"]).to_csv(interim, index=False)
    print(f"wrote {interim} ({len(communes)} rows)")

    ref = build_reference()
    errors = check_reference(ref)
    if errors:
        raise SystemExit(f"reference table failed its checks: {errors}")

    out = save_reference(ref)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
