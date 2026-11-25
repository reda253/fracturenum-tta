"""Shared helpers for the FractureNum TTA pipeline. Import from here, never copy."""
import re
import unicodedata

import numpy as np
import pandas as pd

from src import config

_STRIP = re.compile(r"\b(commune|municipalite|de|d|el|al)\b")

# HCP conventional signs ("Signes_Conventionnels" sheet): "…" not applicable,
# "." unavailable, "-" nil; the douar workbook also writes "X" for unavailable
MISSING_TOKENS = {"…", ".", "-", "", "nan", "none", "x"}


def to_float(value) -> float:
    """Spreadsheet cell -> float. HCP missing signs become NaN, never zero."""
    if value is None:
        return float("nan")
    if isinstance(value, (int, float, np.integer, np.floating)):
        return float("nan") if pd.isna(value) else float(value)
    text = str(value).strip()
    if text.lower() in MISSING_TOKENS:
        return float("nan")
    text = (
        text.replace(" ", "").replace(" ", "").replace(" ", "")
        .replace(",", ".").replace("%", "")
    )
    try:
        return float(text)
    except ValueError:
        return float("nan")


def hcp_code(value) -> str:
    """HCP geographic code as text (the workbooks store it as a number)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    if isinstance(value, (float, np.floating)):
        value = int(value)
    return re.sub(r"\s+", "", str(value))


def norm(s) -> str:
    """Accent-free, prefix-free lowercase key used for name matching."""
    if s is None or (isinstance(s, float) and np.isnan(s)):
        return ""
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    s = _STRIP.sub(" ", s.lower())
    return re.sub(r"[^a-z]", "", s)


def load_communes(require_codes: bool = True):
    """Reference table reprojected to metres. Falls back to the OSM extract."""
    import geopandas as gpd

    ref = config.PROCESSED / "communes_ref.gpkg"
    path = ref if ref.exists() else config.INTERIM / "osm_communes_tta.gpkg"
    gdf = gpd.read_file(path)

    if "code_commune" in gdf.columns:
        gdf["code_commune"] = gdf["code_commune"].astype(str)
    elif require_codes:
        raise KeyError(
            f"{path.name} has no 'code_commune' column: the reference table is "
            "not built yet, pass require_codes=False to work on names only"
        )
    return gdf.to_crs(config.CRS_METRIC)


def wmean(values, weights) -> float:
    """Weighted mean, ignoring NaN values and NaN weights."""
    v = np.asarray(values, dtype="float64")
    w = np.asarray(weights, dtype="float64")
    ok = np.isfinite(v) & np.isfinite(w)
    if not ok.any() or w[ok].sum() <= 0:
        return float("nan")
    return float(np.average(v[ok], weights=w[ok]))


def wmedian(values, weights) -> float:
    """Weighted median, ignoring NaN values and NaN weights."""
    v = np.asarray(values, dtype="float64")
    w = np.asarray(weights, dtype="float64")
    ok = np.isfinite(v) & np.isfinite(w)
    if not ok.any() or w[ok].sum() <= 0:
        return float("nan")
    v, w = v[ok], w[ok]
    order = np.argsort(v)
    v, cum = v[order], np.cumsum(w[order])
    return float(v[np.searchsorted(cum, 0.5 * cum[-1])])


def check_commune_table(
    df, *, n: int = config.N_COMMUNES, codes=None, allowed_missing=()
) -> dict:
    """Return {check_name: detail}. An empty dict means every check passed.

    ``allowed_missing`` lists the columns that may exceed 10% NaN for a
    documented reason (rural-only indicators, no measurement at all).
    Columns ending in ``_trend_pct`` are changes over time, not shares, so they
    are not range-checked.
    """
    errs = {}

    if len(df) != n:
        errs["n_rows"] = len(df)

    if "code_commune" in df.columns:
        if df["code_commune"].isna().any():
            errs["code_null"] = int(df["code_commune"].isna().sum())
        if df["code_commune"].duplicated().any():
            errs["code_duplicated"] = (
                df.loc[df["code_commune"].duplicated(), "code_commune"].tolist()
            )
        if codes is not None:
            missing = set(codes) - set(df["code_commune"].dropna())
            if missing:
                errs["code_missing"] = sorted(missing)

    if "pop_2024" in df.columns:
        total = float(df["pop_2024"].sum())
        if abs(total - config.POP_TOTAL_TTA) > 1:
            errs["pop_total"] = total

    for col in df.columns:
        if col.startswith("flag_") or not col.endswith("_pct") or col.endswith("_trend_pct"):
            continue
        if pd.api.types.is_numeric_dtype(df[col]):
            s = df[col].dropna()
            if len(s) and (s.lt(0).any() or s.gt(100).any()):
                errs[f"{col}_range"] = (float(s.min()), float(s.max()))

    nan_share = df.isna().mean()
    heavy = nan_share[(nan_share > 0.10) & ~nan_share.index.isin(list(allowed_missing))]
    if len(heavy):
        errs["nan_over_10pct"] = heavy.round(3).to_dict()

    return errs


def save_processed(df, name: str, allowed_missing=()):
    """Write data/processed/<name>.csv once the acceptance checks pass."""
    from geopandas import GeoDataFrame

    if isinstance(df, GeoDataFrame):
        raise ValueError("use .to_file() for geometries; save_processed is for tables")
    errs = check_commune_table(df, allowed_missing=allowed_missing)
    if errs:
        raise ValueError(f"{name}: acceptance checks failed -> {errs}")
    out = config.PROCESSED / f"{name}.csv"
    df.to_csv(out, index=False)
    return out
