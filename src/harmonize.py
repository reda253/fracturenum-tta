"""Harmonize: merge the four feature layers into one table per commune.

Run with ``python -m src.harmonize`` (last step of ``make features``).

Reads the commune reference and the four layer tables written by
``population``, ``census``, ``accessibility`` and ``connectivity``, and writes:

data/processed/communes_features.csv    one row per commune, no geometry
data/processed/communes_features.gpkg   same table with the commune polygons

Harmonize only merges and checks. It does not impute, normalise or winsorise:
the table stays in real units for the dashboard, and ``index`` does the
transforms. A missing value stays NaN (never 0) and keeps its layer's flag.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import config
from src.utils import check_commune_table, save_processed

# reference columns carried into the table, in this order
REF_COLUMNS = [
    "code_commune", "name_fr", "province", "province_code",
    "is_urban", "pop_urban_pct", "pop_2024", "area_km2",
]

# columns a layer may repeat: they must equal the reference, then are dropped
SHARED_WITH_REF = {"name_fr": "exact", "pop_2024": "exact", "area_km2": 0.01}

# columns allowed above 10% NaN although their NaN are not the urban communes
ALLOWED_SPARSE = {
    "fixed_dl_mbps_wmed": "no fixed Ookla test at all in 16 communes",
    "mobile_dl_trend_pct": "trend computed only when both periods pass the thresholds",
    # supplements: HCP publishes urban housing only for the 37 communes with an
    # urban part (17 urban communes + 20 rural communes with an urban centre)
    **{column: "urban housing: only the 37 communes with an urban part" for column in (
        "urb_vacant_housing_pct", "urb_precarious_housing_pct",
        "urb_no_public_electricity_pct", "urb_no_public_water_pct",
        "urb_no_public_sewer_pct", "urb_housing_deficit_rate",
    )},
}

FLAG_VALUES = ("observed", "estimated", "low_sample", "missing")

# columns that must never be negative: times, speeds, latencies, distances
NON_NEGATIVE_SUFFIXES = ("_min_wmean", "_min_wmean_winter", "_mbps_wmed", "_ms_wmed", "_km")


# --- read -------------------------------------------------------------------
def read_reference(path=None):
    """Commune reference with geometry, ``code_commune`` as text."""
    import geopandas as gpd

    path = path or config.COMMUNES_REF
    if not path.exists():
        raise FileNotFoundError(f"{path} missing: run `make referential` first")
    ref = gpd.read_file(path)
    missing = set(REF_COLUMNS) - set(ref.columns)
    if missing:
        raise ValueError(f"{path.name} lacks {sorted(missing)}")
    ref["code_commune"] = ref["code_commune"].astype(str)
    return ref[REF_COLUMNS + ["geometry"]]


def read_layer(path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"{path} missing: run `make features` first")
    return pd.read_csv(path, dtype={"code_commune": str})


# --- merge ------------------------------------------------------------------
def _same(a: pd.Series, b: pd.Series, rule) -> bool:
    if rule == "exact":
        return bool((a.astype(str) == b.astype(str)).all())
    return bool(np.allclose(a.astype(float), b.astype(float), atol=rule))


def merge_layers(ref: pd.DataFrame, layers: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Left-join each layer on ``code_commune``.

    A layer may repeat a reference column listed in ``SHARED_WITH_REF`` only if
    its values are identical; any other repeated column is an error, so no
    value is silently overwritten.
    """
    out = pd.DataFrame(ref.drop(columns="geometry", errors="ignore")).copy()
    codes = set(out["code_commune"])
    for name, layer in layers.items():
        layer = layer.copy()
        layer["code_commune"] = layer["code_commune"].astype(str)
        if layer["code_commune"].duplicated().any():
            raise ValueError(f"{name}: duplicated code_commune")
        if set(layer["code_commune"]) != codes:
            diff = sorted(codes ^ set(layer["code_commune"]))
            raise ValueError(f"{name}: commune codes differ from the reference: {diff[:10]}")

        shared = (set(layer.columns) & set(out.columns)) - {"code_commune"}
        unexpected = shared - set(SHARED_WITH_REF)
        if unexpected:
            raise ValueError(f"{name}: columns already present: {sorted(unexpected)}")
        aligned = layer.set_index("code_commune").reindex(out["code_commune"])
        for column in sorted(shared):
            if not _same(out[column].reset_index(drop=True),
                         aligned[column].reset_index(drop=True), SHARED_WITH_REF[column]):
                raise ValueError(f"{name}: {column} differs from the reference")
        out = out.merge(layer.drop(columns=sorted(shared)), on="code_commune", how="left")

    out.insert(out.columns.get_loc("is_urban") + 1, "is_rural", ~out["is_urban"].astype(bool))
    return out


# --- checks -----------------------------------------------------------------
def sparse_columns(df: pd.DataFrame) -> set[str]:
    """Columns allowed above 10% NaN.

    Structural: NaN exactly for the urban communes (rural-only indicators).
    Documented: listed in ``ALLOWED_SPARSE``.
    """
    urban = df["is_urban"].astype(bool).to_numpy()
    allowed = set()
    for column in df.columns:
        nan = df[column].isna().to_numpy()
        if nan.any() and np.array_equal(nan, urban):
            allowed.add(column)
    return allowed | set(ALLOWED_SPARSE)


def check_flags(df: pd.DataFrame) -> dict:
    """Every flag value is a shared value or a subtype ``<value>_<detail>``."""
    bad = {}
    for column in (c for c in df.columns if c.startswith("flag_")):
        values = set(df[column].dropna().astype(str))
        wrong = sorted(
            v for v in values
            if v not in FLAG_VALUES and not v.startswith(tuple(f"{f}_" for f in FLAG_VALUES))
        )
        if wrong:
            bad[column] = wrong
        if df[column].isna().any():
            bad[f"{column}_null"] = int(df[column].isna().sum())
    return bad


def check_features(df: pd.DataFrame, dictionary: pd.DataFrame) -> dict:
    """All acceptance checks of the harmonised table. Empty dict = pass."""
    errors = check_commune_table(
        df, codes=set(df["code_commune"]), allowed_missing=sparse_columns(df)
    )

    by_province = df.groupby("province")["pop_2024"].sum()
    expected = pd.Series(config.PROVINCE_POP)
    gap = (by_province.reindex(expected.index) - expected).abs()
    if gap.isna().any() or (gap > 1).any():
        errors["province_pop"] = gap[gap.isna() | (gap > 1)].to_dict()

    negative = [
        c for c in df.columns
        if c.endswith(NON_NEGATIVE_SUFFIXES) and not c.startswith("flag_")
        and pd.api.types.is_numeric_dtype(df[c]) and (df[c].dropna() < 0).any()
    ]
    if negative:
        errors["negative_values"] = negative

    rho = df["internet_use_est_pct"].corr(df["illiteracy_10p_pct"], method="spearman")
    if not rho < 0:
        errors["internet_vs_illiteracy"] = rho

    flags = check_flags(df)
    if flags:
        errors["flags"] = flags

    undocumented = sorted(set(df.columns) - set(dictionary["column"]))
    if undocumented:
        errors["undocumented"] = undocumented

    return errors


# --- main -------------------------------------------------------------------
def build():
    """Merged table (GeoDataFrame) and the list of failed checks."""
    import geopandas as gpd

    ref = read_reference()
    layers = {name: read_layer(path) for name, path in config.LAYER_TABLES.items()}
    table = merge_layers(ref, layers)
    dictionary = pd.read_csv(config.DICTIONARY, dtype=str, keep_default_na=False)
    errors = check_features(table, dictionary)
    geo = gpd.GeoDataFrame(
        table, geometry=ref.set_index("code_commune").loc[table["code_commune"], "geometry"].values,
        crs=ref.crs,
    )
    return geo, errors


def main() -> None:
    table, errors = build()
    if errors:
        raise ValueError(f"communes_features failed its checks: {errors}")

    csv = save_processed(
        pd.DataFrame(table.drop(columns="geometry")), "communes_features",
        allowed_missing=sparse_columns(table),
    )
    table.to_file(config.FEATURES_GPKG, driver="GPKG")

    flags = [c for c in table.columns if c.startswith("flag_")]
    nan = table.drop(columns="geometry").isna().sum()
    print(f"rows            {len(table)}")
    print(f"columns         {table.shape[1] - 1} ({len(flags)} flags)")
    print(f"population      {int(table['pop_2024'].sum()):,}")
    print(f"rural / urban   {int(table['is_rural'].sum())} / {int(table['is_urban'].sum())}")
    print(f"columns with NaN {nan[nan > 0].to_dict()}")
    print(f"wrote {csv}")
    print(f"wrote {config.FEATURES_GPKG}")


if __name__ == "__main__":
    main()
