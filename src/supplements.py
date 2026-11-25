"""Supplementary HCP layer built from the files sent by the Datathon organizers.

Three sources, all received by e-mail on 25 Nov 2026 (``data/raw/datathon-data``):

* multidimensional poverty database (May 2025): MPI, poverty and vulnerability
  rates, and the share of the population deprived of means of communication,
  for 2014 and 2024. It is the only *observed* commune-level ICT measure we
  have, so it validates the small-area internet estimates of ``census``;
* urban housing stock indicators 2024: housing quality and network connections
  of the urban part of each commune (the 17 urban communes plus the urban
  centres of 20 rural ones);
* the douar workbook, second sheet: mean distance from dwellings to the
  drivable road, primary school, collège, lycée and health facility. These are
  aggregated per commune, weighted by douar population. Rural-only.

The XY coordinates of the douars are confidential and are not read here (see
``src/validate_xy.py``).

The source files are private (not downloadable). Without them, ``main`` keeps
the committed ``supplements_communes.csv`` so that ``make features`` still runs
on a fresh clone.

Run: ``python -m src.supplements`` (build, before ``harmonize``) and
``python -m src.supplements --validate`` (after ``harmonize``).
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from src import config
from src.utils import check_commune_table, hcp_code, to_float

# committed reference written by ``make referential``: code, urban/rural status
REFERENCE_CSV = config.INTERIM / "hcp_communes_2024.csv"

# --- poverty database: column positions in the ``Ensemble`` sheet ------------
POVERTY_SHEET = "Ensemble"
POVERTY_FIRST_ROW = 6
# Tanger is published as a "préfecture d'arrondissement", the others as communes
POVERTY_LEVELS = {"commune", "préfecture d'arrondissement"}
POVERTY_COLUMNS = {
    4: "mpi",              # MPI = H x A, between 0 and 1
    5: "poverty",          # H, % of the population
    6: "intensity",        # A, mean % of deprivations among the poor
    7: "vuln",             # % of the population vulnerable to poverty
    17: "comm_deprived",   # % deprived of means of communication (assets)
}

# --- urban housing: column positions -----------------------------------------
HOUSING_FIRST_ROW = 5
HOUSING_COLUMNS = {
    4: "urb_vacant_housing_pct",
    15: "urb_precarious_housing_pct",
    53: "urb_public_electricity_pct",
    54: "urb_public_water_pct",
    55: "urb_public_sewer_pct",
    56: "urb_housing_deficit_rate",  # missing units / stock: not a share, can exceed 100
}

# --- douar workbook, second sheet: distance columns (km) ---------------------
DOUAR_DISTANCES = {
    19: "dist_drivable_road_km",
    20: "dist_primary_school_km",
    21: "dist_college_km",
    22: "dist_lycee_km",
    23: "dist_health_km",
}

POVERTY_OUT = [
    "mpi_2024", "poverty_2024_pct", "poverty_intensity_2024_pct", "poverty_vuln_2024_pct",
    "poverty_2014_pct", "comm_deprived_2024_pct", "comm_deprived_2014_pct",
    "comm_deprived_change_pts",
]
HOUSING_OUT = [
    "urb_vacant_housing_pct", "urb_precarious_housing_pct", "urb_no_public_electricity_pct",
    "urb_no_public_water_pct", "urb_no_public_sewer_pct", "urb_housing_deficit_rate",
]
DISTANCE_OUT = list(DOUAR_DISTANCES.values())


def _find(pattern: str):
    matches = sorted(config.DATATHON_DIR.glob(pattern))
    if not matches:
        raise FileNotFoundError(
            f"{config.DATATHON_DIR}/{pattern} not found: these files come from the "
            "Datathon organizers (e-mail of 25 Nov 2026), they cannot be downloaded"
        )
    return matches[-1]


def _codes(series: pd.Series) -> pd.Series:
    return series.map(hcp_code)


def _numeric(frame: pd.DataFrame, columns) -> pd.DataFrame:
    return frame[list(columns)].apply(lambda s: s.map(to_float))


# --- readers ----------------------------------------------------------------
def read_poverty(path=None) -> pd.DataFrame:
    """One row per commune code: 2024 and 2014 poverty and communication deprivation."""
    raw = pd.read_excel(path or _find(config.POVERTY_GLOB), sheet_name=POVERTY_SHEET,
                        header=None)
    data = raw.iloc[POVERTY_FIRST_ROW:]
    data = data[data[2].astype(str).str.strip().isin(POVERTY_LEVELS)].copy()
    data["code_commune"] = _codes(data[1])
    data["year"] = pd.to_numeric(data[3], errors="coerce")
    values = _numeric(data, POVERTY_COLUMNS).rename(columns=POVERTY_COLUMNS)
    data = pd.concat([data[["code_commune", "year"]], values], axis=1)
    if data.duplicated(["code_commune", "year"]).any():
        raise ValueError("poverty database: duplicated (code, year) rows")

    wide = data.pivot(index="code_commune", columns="year")
    out = pd.DataFrame(index=wide.index)
    out["mpi_2024"] = wide[("mpi", 2024)]
    out["poverty_2024_pct"] = wide[("poverty", 2024)]
    out["poverty_intensity_2024_pct"] = wide[("intensity", 2024)]
    out["poverty_vuln_2024_pct"] = wide[("vuln", 2024)]
    out["poverty_2014_pct"] = wide[("poverty", 2014)]
    out["comm_deprived_2024_pct"] = wide[("comm_deprived", 2024)]
    out["comm_deprived_2014_pct"] = wide[("comm_deprived", 2014)]
    out["comm_deprived_change_pts"] = out["comm_deprived_2024_pct"] - out["comm_deprived_2014_pct"]
    return out.reset_index()


def read_urban_housing(path=None) -> pd.DataFrame:
    """Urban housing indicators; ``_`` (no urban part) becomes NaN."""
    raw = pd.read_excel(path or _find(config.URBAN_HOUSING_GLOB), sheet_name=0, header=None)
    data = raw.iloc[HOUSING_FIRST_ROW:].copy()
    data = data[data[0].notna()]
    values = _numeric(data, HOUSING_COLUMNS).rename(columns=HOUSING_COLUMNS)
    out = pd.concat([_codes(data[0]).rename("code_commune"), values], axis=1)
    out = out.drop_duplicates("code_commune")
    for network in ("electricity", "water", "sewer"):
        out[f"urb_no_public_{network}_pct"] = 100.0 - out.pop(f"urb_public_{network}_pct")
    return out[["code_commune"] + HOUSING_OUT]


def read_douar_distances(douars: pd.DataFrame, path=None) -> pd.DataFrame:
    """Douar distances -> population-weighted commune means and coverage.

    ``douars`` is ``data/interim/douars_tta.csv`` (written by ``census``): it
    carries the douar -> commune crosswalk, so it is not rebuilt here.
    """
    raw = pd.read_excel(path or _find(config.DOUARS_DATATHON_GLOB), sheet_name=1, header=None)
    data = raw[pd.to_numeric(raw[8], errors="coerce").notna()].copy()
    data["code_douar"] = _codes(data[0])
    distances = _numeric(data, DOUAR_DISTANCES).rename(columns=DOUAR_DISTANCES)
    data = pd.concat([data[["code_douar"]], distances], axis=1)

    keyed = douars.assign(code_douar=douars["code_douar"].astype(str))
    merged = keyed[["code_douar", "code_commune", "population"]].merge(
        data, on="code_douar", how="left", validate="one_to_one"
    )
    if merged[DISTANCE_OUT].notna().any(axis=1).sum() == 0:
        raise ValueError("douar distances: no douar code matched douars_tta.csv")

    rows = []
    for code, group in merged.groupby("code_commune"):
        total = group["population"].sum()
        row = {"code_commune": str(code)}
        covered = group[DISTANCE_OUT[0]].notna()
        row["dist_douar_coverage_pct"] = (
            100.0 * group.loc[covered, "population"].sum() / total if total > 0 else np.nan
        )
        for column in DISTANCE_OUT:
            ok = group[column].notna() & (group["population"] > 0)
            weights = group.loc[ok, "population"]
            row[column] = (
                float(np.average(group.loc[ok, column], weights=weights))
                if weights.sum() > 0 else np.nan
            )
        rows.append(row)
    return pd.DataFrame(rows)


# --- assemble ---------------------------------------------------------------
def build(ref: pd.DataFrame, poverty: pd.DataFrame, housing: pd.DataFrame,
          distances: pd.DataFrame) -> pd.DataFrame:
    """One row per commune, with quality flags."""
    out = ref[["code_commune", "is_urban", "pop_urban_pct"]].copy()
    out["code_commune"] = out["code_commune"].astype(str)
    out = out.merge(poverty, on="code_commune", how="left")
    out = out.merge(housing, on="code_commune", how="left")
    out = out.merge(distances, on="code_commune", how="left")

    urban = out["is_urban"].astype(bool)
    # rural-only: urban communes have no douars, keep them NaN (never 0)
    out.loc[urban, DISTANCE_OUT + ["dist_douar_coverage_pct"]] = np.nan

    out["flag_poverty"] = np.where(out["poverty_2024_pct"].notna(), "observed", "missing")
    out["flag_urb_housing"] = np.where(
        out["urb_precarious_housing_pct"].notna(), "observed", "missing"
    )
    coverage = out["dist_douar_coverage_pct"]
    out["flag_douar_distances"] = np.where(
        out["dist_health_km"].isna(), "missing",
        np.where(coverage < config.LOW_SAMPLE_COVERAGE, "low_sample", "observed"),
    )

    for column in POVERTY_OUT + HOUSING_OUT + ["dist_douar_coverage_pct"]:
        out[column] = out[column].round(4 if column == "mpi_2024" else 2)
    out[DISTANCE_OUT] = out[DISTANCE_OUT].round(3)

    columns = (["code_commune"] + POVERTY_OUT + HOUSING_OUT + DISTANCE_OUT
               + ["dist_douar_coverage_pct", "flag_poverty", "flag_urb_housing",
                  "flag_douar_distances"])
    return out[columns].sort_values("code_commune").reset_index(drop=True)


def check(table: pd.DataFrame, ref: pd.DataFrame) -> dict:
    """Shared acceptance checks; urban-only and rural-only columns may be sparse."""
    sparse = HOUSING_OUT + DISTANCE_OUT + ["dist_douar_coverage_pct"]
    errors = check_commune_table(table, codes=set(ref["code_commune"].astype(str)),
                                 allowed_missing=sparse)
    if table["poverty_2024_pct"].isna().any():
        errors["poverty_missing"] = table.loc[table["poverty_2024_pct"].isna(),
                                              "code_commune"].tolist()
    urban = set(ref.loc[ref["is_urban"].astype(bool), "code_commune"].astype(str))
    no_housing = set(table.loc[table["urb_precarious_housing_pct"].isna(), "code_commune"])
    if urban & no_housing:
        errors["urban_without_housing"] = sorted(urban & no_housing)
    negative = [c for c in DISTANCE_OUT if (table[c].dropna() < 0).any()]
    if negative:
        errors["negative_distances"] = negative
    return errors


# --- validation of the internet estimates ------------------------------------
def validate_internet(table: pd.DataFrame) -> pd.DataFrame:
    """Rank agreement between observed deprivation and modelled ICT estimates.

    ``table`` is the harmonised commune table (needs the census, accessibility
    and supplements columns). A *negative* Spearman between communication
    deprivation and internet use is the expected direction.
    """
    pairs = [
        ("comm_deprived_2024_pct", "internet_use_est_pct", "-"),
        ("comm_deprived_2024_pct", "mobile_own_est_pct", "-"),
        ("comm_deprived_2024_pct", "computer_own_est_pct", "-"),
        ("poverty_2024_pct", "internet_use_est_pct", "-"),
        ("dist_health_km", "tt_health_min_wmean", "+"),
        ("dist_college_km", "tt_secondary_school_min_wmean", "+"),
        ("dist_lycee_km", "tt_secondary_school_min_wmean", "+"),
        ("dist_drivable_road_km", "track_share_pct", "+"),
    ]
    urban = table["is_urban"].astype(bool)
    groups = {"all": ~urban | urban, "rural": ~urban, "urban": urban}
    rows = []
    for observed, modelled, expected in pairs:
        if observed not in table or modelled not in table:
            continue
        for name, mask in groups.items():
            sub = table.loc[mask, [observed, modelled]].dropna()
            if len(sub) < 10:
                continue
            rho = sub[observed].corr(sub[modelled], method="spearman")
            rows.append({
                "observed": observed, "modelled": modelled, "group": name,
                "n": len(sub), "spearman": round(float(rho), 3),
                "expected_sign": expected,
                "agrees": bool(np.sign(rho) == (1 if expected == "+" else -1)),
            })
    return pd.DataFrame(rows)


def largest_disagreements(table: pd.DataFrame, k: int = 10) -> pd.DataFrame:
    """Communes where the deprivation rank and the internet-use rank differ most."""
    sub = table[["code_commune", "name_fr", "province", "comm_deprived_2024_pct",
                 "internet_use_est_pct"]].dropna().copy()
    # high deprivation should go with low internet use: compare opposite ranks
    sub["rank_deprived"] = sub["comm_deprived_2024_pct"].rank(pct=True)
    sub["rank_internet_low"] = (-sub["internet_use_est_pct"]).rank(pct=True)
    sub["rank_gap"] = (sub["rank_deprived"] - sub["rank_internet_low"]).round(3)
    return sub.reindex(sub["rank_gap"].abs().sort_values(ascending=False).index).head(k)


def plot_validation(table: pd.DataFrame, path=None) -> None:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 5))
    for province, group in table.groupby("province"):
        ax.scatter(group["internet_use_est_pct"], group["comm_deprived_2024_pct"],
                   s=18, alpha=0.8, label=province)
    rho = table["internet_use_est_pct"].corr(table["comm_deprived_2024_pct"],
                                             method="spearman")
    ax.set_xlabel("Utilisation d'internet estimée, 5 ans et plus (%)")
    ax.set_ylabel("Privation en moyens de communication, 2024 (%)")
    ax.set_title(f"Estimation vs privation observée (HCP), Spearman ρ = {rho:.2f}")
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    fig.savefig(path or config.ICT_POVERTY_FIG, dpi=150)
    plt.close(fig)


def run_validation() -> pd.DataFrame | None:
    """Validation outputs, written only when the harmonised table has the columns."""
    if not config.FEATURES_CSV.exists():
        return None
    table = pd.read_csv(config.FEATURES_CSV, dtype={"code_commune": str})
    if "comm_deprived_2024_pct" not in table:
        return None
    result = validate_internet(table)
    result.to_csv(config.ICT_POVERTY_VALIDATION, index=False)
    plot_validation(table)
    return result


def read_reference(path=None) -> pd.DataFrame:
    """Commune codes with their urban/rural status (no dependency on ``census``)."""
    ref = pd.read_csv(path or REFERENCE_CSV, dtype={"code_commune": str})
    if len(ref) != config.N_COMMUNES:
        raise ValueError("run `make referential` first: reference table is incomplete")
    return ref[["code_commune", "is_urban", "pop_urban_pct"]]


def has_private_files() -> bool:
    """True when the three Datathon workbooks read by this module are on disk."""
    return all(any(config.DATATHON_DIR.glob(pattern)) for pattern in
               (config.POVERTY_GLOB, config.URBAN_HOUSING_GLOB, config.DOUARS_DATATHON_GLOB))


def build_layer() -> pd.DataFrame | None:
    """Build and write the layer; keep the committed table when the files are absent."""
    if not has_private_files():
        if config.SUPPLEMENTS_OUT.exists():
            print("supplements: Datathon files absent from data/raw/datathon-data, "
                  "keeping the committed supplements_communes.csv")
            return None
        raise FileNotFoundError(
            "supplements: no Datathon files in data/raw/datathon-data and no committed "
            f"{config.SUPPLEMENTS_OUT.name}; ask the team for the files (e-mail of 25 Nov 2026)"
        )
    try:
        import xlrd  # noqa: F401  (pandas needs it for the .xls poverty base)
    except ImportError as exc:
        raise ImportError(
            "xlrd is missing: rebuild the image after pulling (`docker compose build`, or "
            "`docker build -t fracturenum-tta:latest .`)"
        ) from exc

    ref = read_reference()
    douars = pd.read_csv(config.DOUARS_OUT, dtype={"code_douar": str, "code_commune": str})
    table = build(ref, read_poverty(), read_urban_housing(), read_douar_distances(douars))
    errors = check(table, ref)
    if errors:
        raise ValueError(f"supplements_communes.csv failed its checks: {errors}")
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    table.to_csv(config.SUPPLEMENTS_OUT, index=False)

    print(f"rows                    {len(table)}")
    print(f"poverty observed        {(table['flag_poverty'] == 'observed').sum()}")
    print(f"urban housing observed  {(table['flag_urb_housing'] == 'observed').sum()}")
    print("douar distances         "
          f"{table['flag_douar_distances'].value_counts().to_dict()}")
    print(f"comm deprived 2024 med  {table['comm_deprived_2024_pct'].median():.2f}%")
    return table


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--validate", action="store_true",
                        help="validate the harmonised table (run after `harmonize`)")
    args = parser.parse_args(argv)

    if not args.validate:
        build_layer()
        return
    # reads communes_features.csv, so it must run after harmonize (Makefile order)
    validation = run_validation()
    if validation is None:
        raise FileNotFoundError(
            "communes_features.csv missing or without the supplements columns: "
            "run `python -m src.harmonize` first"
        )
    print(validation[validation["group"] == "all"].to_string(index=False))


if __name__ == "__main__":
    main()
