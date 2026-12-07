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


# --- temporary axis scores --------------------------------------------------
# Used by clustering and spatial until src.index writes ivnc_results.csv.
# Same selection as docs/03_indice_ivnc.md, simplified: orient, log1p where the
# plan asks for it, winsorise P1-P99, min-max, then the mean per axis.
# Delete once the index is merged: both modules switch to ivnc_results.csv.
TEMP_AXIS_INDICATORS = {
    "A": ["mobile_dl_mbps_wmed", "mobile_lat_ms_wmed", "fixed_dl_mbps_wmed",
          "mobile_tests_per_1000", "internet_cafe_per_10k"],
    "B": ["illiteracy_10p_f_pct", "primary_or_less_pct", "reads_french_pct",
          "pop_60p_pct"],
    "C": ["unemployment_pct", "activity_f_pct", "no_running_water_pct",
          "wood_fuel_pct", "establishments_per_1000", "rural_smod_pop_pct"],
    "D": ["tt_admin_min_wmean", "tt_health_min_wmean",
          "pop_over_30min_any_public_pct", "slope_wmean_deg",
          "dist_paved_road_km", "dispersed_douar_pop_pct"],
}
TEMP_LOG1P = {
    "mobile_lat_ms_wmed", "mobile_tests_per_1000", "internet_cafe_per_10k",
    "wood_fuel_pct", "pop_over_30min_any_public_pct",
}
# rural-only indicators: normalised on the rural communes, NaN for the 17 urban
TEMP_RURAL_ONLY = {"dist_paved_road_km", "dispersed_douar_pop_pct"}


def temporary_axes(features: pd.DataFrame, dictionary: pd.DataFrame) -> pd.DataFrame:
    """Axis scores 0-1 from the raw columns, until the real IVNC exists.

    The dictionary ``direction`` is the single source of truth: ``-`` columns
    are flipped so that every axis reads "higher = more vulnerable". Rural-only
    indicators are winsorised, bounded and oriented on the rural communes only;
    urban communes keep NaN for them and their axis score uses the indicators
    they do have.
    """
    directions = dict(zip(dictionary["column"], dictionary["direction"].fillna("+")))
    rural = features["is_rural"].astype(bool).to_numpy()
    n = len(features)

    axes = {}
    for axis, columns in TEMP_AXIS_INDICATORS.items():
        missing = [c for c in columns if c not in features.columns]
        if missing:
            raise KeyError(f"axis {axis}: columns missing from features: {missing}")

        normalised = []
        for column in columns:
            x = features[column].astype("float64").copy()
            scope = rural if column in TEMP_RURAL_ONLY else np.ones(n, dtype=bool)
            if column in TEMP_LOG1P:
                x = np.log1p(x.clip(lower=0))

            observed = x.to_numpy()[scope]
            observed = observed[np.isfinite(observed)]
            if observed.size == 0:
                normalised.append(pd.Series(np.nan, index=features.index))
                continue
            low, high = np.quantile(observed, [0.01, 0.99])
            if high > low:
                x = x.clip(low, high)
            if directions.get(column, "+") == "-":
                # orient on the observed maximum (numpy max() would propagate NaN)
                x = observed.max() - x

            scoped = x.to_numpy()[scope]
            scoped = scoped[np.isfinite(scoped)]
            span = float(scoped.max() - scoped.min())
            x = (x - scoped.min()) / span if span > 0 else x * 0.0
            normalised.append(x)

        axes[f"axis_{axis}"] = pd.concat(normalised, axis=1).mean(axis=1, skipna=True)

    return pd.DataFrame(axes, index=features.index)
