
from pathlib import Path
import sys
import warnings

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio

from rasterio.features import rasterize
from shapely import wkt
from scipy.spatial import cKDTree


# ============================================================
# 1. CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import INTERIM, PROCESSED
from src.utils import norm


COMMUNES_FILE = PROCESSED / "communes_ref.gpkg"
OPENCELLID_FILE = INTERIM / "opencellid_tta.parquet"
POP_GRID_FILE = INTERIM / "pop_grid_tta.tif"
ANRT_FILE = INTERIM / "anrt_indicators_2019_2024.csv"

EXPECTED_COMMUNES = 146
EXPECTED_OOKLA_FILES = 14

MIN_TESTS = 30
MIN_DEVICES = 10

PERIODS = [
    (2025, 1),
    (2025, 2),
    (2025, 3),
    (2025, 4),
    (2026, 1),
    (2026, 2),
    (2026, 3),
]

RECENT_PERIODS = [
    (2025, 4),
    (2026, 1),
    (2026, 2),
    (2026, 3),
]

METRICS = {
    "download_mbps_wmed": "download_mbps",
    "upload_mbps_wmed": "upload_mbps",
    "latency_ms_wmed": "latency_ms",
}


# Correspondances vérifiées géographiquement

ALIASES = {
    # Correspondances validées géographiquement
    "aouamra": "Laouamra",
    "azzinate": "Sebt Azzinate",
    "ainlahcen": "Ain Lahsan",
    "bniahmedcharqia": "Bni Ahmed Cherqia",
    "bnikarrich": "Dar Bni Karrich",
    "boujediane": "Boujedyane",
    "khemissahel": "Sahel",
    "ouazzane": "Ouezzane",
    "rissananord": "Rissana Chamalia",
    "stehat": "Steha",
    "tatoufet": "Tatoft",
    "younane": "Iounane",
    "zarkat": "Zarkt",

    # Deuxième série validée géographiquement
    "benibechir": "Bni Bchir",
    "benifaghloum": "Bni Faghloum",
    "benimansour": "Bni Mansour",
    "chakran": "Chakrane",
    "kalaatbooqorra": "Kalaat Bouqorra",
    "mancoura": "Mansoura",
    "moqrisset": "Moqrissat",
    "ounnana": "Ouannana",
    "rissanasud": "Rissana Janoubia",
    "soukkolla": "Souk L'qolla",
    "zouaiatsidiabdelkader": "Zaouiat Sidi Abdelkader",
}


# ============================================================
# 2. OUTILS
# ============================================================

def canonical_commune(value, name_mapping):
    """Associe un nom Ookla à un nom officiel."""

    key = norm(value)

    if key in name_mapping:
        return name_mapping[key]

    if key in ALIASES:
        return ALIASES[key]

    return None


def weighted_mean(values, weights):
    """Calcule une moyenne arithmétique pondérée."""

    values = pd.to_numeric(values, errors="coerce")
    weights = pd.to_numeric(weights, errors="coerce")

    valid = (
        values.notna()
        & weights.notna()
        & (weights > 0)
    )

    if not valid.any():
        return np.nan

    return np.average(
        values[valid],
        weights=weights[valid]
    )


def read_tile_polygon(value):
    """Convertit le WKT d'une tuile en géométrie."""

    if not isinstance(value, str):
        return None

    try:
        geom = wkt.loads(value)

        if geom.is_empty or not geom.is_valid:
            return None

        return geom

    except Exception:
        return None


# ============================================================
# 3. REFERENTIEL OFFICIEL DES COMMUNES
# ============================================================

def load_commune_reference():

    print("Chargement du référentiel officiel...")

    if not COMMUNES_FILE.exists():
        raise FileNotFoundError(COMMUNES_FILE)

    communes = gpd.read_file(COMMUNES_FILE)

    required = [
        "code_commune",
        "name_fr",
        "geometry",
    ]

    missing = [
        col for col in required
        if col not in communes.columns
    ]

    if missing:
        raise ValueError(
            f"Colonnes absentes du référentiel : {missing}"
        )

    communes["code_commune"] = (
        communes["code_commune"]
        .astype(str)
        .str.strip()
    )

    communes["commune"] = (
        communes["name_fr"]
        .fillna("")
        .astype(str)
        .str.strip()
    )

    if communes["code_commune"].isna().any():
        raise ValueError("Codes communaux manquants.")

    if communes["code_commune"].duplicated().any():
        raise ValueError("Codes communaux dupliqués.")

    if len(communes) != EXPECTED_COMMUNES:
        raise ValueError(
            f"{EXPECTED_COMMUNES} communes attendues, "
            f"{len(communes)} trouvées."
        )

    if communes.geometry.isna().any():
        raise ValueError("Géométries communales manquantes.")

    name_mapping = {}

    for name in communes["commune"]:

        key = norm(name)

        if key in name_mapping:
            if name_mapping[key] != name:
                raise ValueError(
                    f"Collision de noms normalisés : {key}"
                )

        name_mapping[key] = name

    print(f"Communes chargées : {len(communes)}")
    print("Codes communaux uniques :", communes["code_commune"].nunique())

    return communes, name_mapping


# ============================================================
# 4. CHARGEMENT DES STATISTIQUES OOKLA
# ============================================================

def load_ookla_files(name_mapping):

    print("\nChargement des statistiques Ookla...")

    files = sorted(INTERIM.glob("ookla_stats_*.csv"))

    if len(files) != EXPECTED_OOKLA_FILES:
        raise ValueError(
            f"{EXPECTED_OOKLA_FILES} fichiers attendus, "
            f"{len(files)} trouvés."
        )

    required = [
        "commune",
        "download_mbps_wmed",
        "upload_mbps_wmed",
        "latency_ms_wmed",
        "n_tiles",
        "total_tests",
        "total_devices_proxy",
        "sufficient_sample",
        "quality_status",
        "type",
        "year",
        "quarter",
    ]

    all_data = []
    unknown_names = set()

    for file in files:

        df = pd.read_csv(
            file,
            encoding="utf-8-sig"
        )

        missing = [
            col for col in required
            if col not in df.columns
        ]

        if missing:
            raise ValueError(
                f"Colonnes absentes dans {file.name} : {missing}"
            )

        df["commune_original"] = df["commune"]

        df["commune"] = df["commune"].apply(
            lambda x: canonical_commune(x, name_mapping)
        )

        unknown = df.loc[
            df["commune"].isna(),
            "commune_original"
        ].dropna().unique()

        unknown_names.update(unknown)

        if unknown_names:
            continue

        numeric_columns = [
            "download_mbps_wmed",
            "upload_mbps_wmed",
            "latency_ms_wmed",
            "n_tiles",
            "total_tests",
            "total_devices_proxy",
            "year",
            "quarter",
        ]

        for col in numeric_columns:
            df[col] = pd.to_numeric(
                df[col],
                errors="coerce"
            )

        df["sufficient_sample"] = (
            df["sufficient_sample"]
            .astype(str)
            .str.strip()
            .str.lower()
            .isin(["true", "1", "yes"])
        )

        df["type"] = (
            df["type"]
            .astype(str)
            .str.strip()
            .str.lower()
        )

        df["quality_status"] = (
            df["quality_status"]
            .fillna("unknown")
            .astype(str)
        )

        if df.duplicated(
            ["commune", "type", "year", "quarter"]
        ).any():

            raise ValueError(
                f"Doublons dans {file.name}"
            )

        all_data.append(df[required])

    if unknown_names:
        raise ValueError(
            "Nouvelles communes Ookla non reconnues :\n"
            + "\n".join(sorted(map(str, unknown_names)))
        )

    data = pd.concat(
        all_data,
        ignore_index=True
    )

    combinations = data[
        ["type", "year", "quarter"]
    ].drop_duplicates()

    if len(combinations) != EXPECTED_OOKLA_FILES:
        raise ValueError(
            "Les 14 combinaisons type/année/trimestre "
            "ne sont pas présentes."
        )

    print("Fichiers Ookla chargés :", len(files))
    print("Lignes statistiques :", len(data))
    print("Communes reconnues :", data["commune"].nunique())

    return data


# ============================================================
# 5. TABLE TRIMESTRIELLE
# ============================================================

def build_quarterly_table(communes, data):

    print("\nConstruction de la table trimestrielle...")

    base = communes[
        ["code_commune", "commune"]
    ].copy()

    tables = []

    combinations = (
        data[["type", "year", "quarter"]]
        .drop_duplicates()
        .sort_values(["year", "quarter", "type"])
    )

    for _, period in combinations.iterrows():

        kind = period["type"]
        year = int(period["year"])
        quarter = int(period["quarter"])

        subset = data[
            (data["type"] == kind)
            & (data["year"] == year)
            & (data["quarter"] == quarter)
        ].copy()

        table = base.merge(
            subset,
            on="commune",
            how="left",
            validate="one_to_one"
        )

        table["type"] = kind
        table["year"] = year
        table["quarter"] = quarter

        for col in [
            "n_tiles",
            "total_tests",
            "total_devices_proxy",
        ]:
            table[col] = (
                pd.to_numeric(table[col], errors="coerce")
                .fillna(0)
                .astype(int)
            )

        table["sufficient_sample"] = (
            table["sufficient_sample"]
            .fillna(False)
            .astype(bool)
        )

        table["quality_status"] = (
            table["quality_status"]
            .fillna("no_data")
        )

        tables.append(table)

    quarterly = pd.concat(
        tables,
        ignore_index=True
    )

    expected_rows = (
        EXPECTED_COMMUNES * EXPECTED_OOKLA_FILES
    )

    if len(quarterly) != expected_rows:
        raise ValueError(
            f"{expected_rows} lignes attendues, "
            f"{len(quarterly)} trouvées."
        )

    if quarterly.duplicated(
        ["code_commune", "type", "year", "quarter"]
    ).any():
        raise ValueError(
            "Doublons dans la table trimestrielle."
        )

    print("Lignes trimestrielles :", len(quarterly))

    return quarterly


# ============================================================
# 6. INDICATEURS RECENTS
# ============================================================


def aggregate_recent_period(quarterly, communes):

    print("\nCalcul des indicateurs récents...")

    recent = quarterly[
        quarterly.apply(
            lambda r: (
                int(r["year"]),
                int(r["quarter"])
            ) in RECENT_PERIODS,
            axis=1
        )
    ].copy()

    base = communes[
        ["code_commune", "commune"]
    ].copy()

    for kind in ["mobile", "fixed"]:

        subset = recent[
            recent["type"] == kind
        ].copy()

        records = []

        for commune, group in subset.groupby("commune"):

            observed = group[
                group["total_tests"] > 0
            ]

            sufficient = group[
                group["sufficient_sample"]
            ]

            record = {
                "commune": commune,
                f"{kind}_n_quarters": len(observed),
                f"{kind}_n_sufficient_quarters": len(sufficient),
                f"{kind}_total_tests": int(
                    group["total_tests"].sum()
                ),
                f"{kind}_total_devices_proxy": int(
                    group["total_devices_proxy"].sum()
                ),
                f"{kind}_total_tiles": int(
                    group["n_tiles"].sum()
                ),
            }

            for source_col, output_col in METRICS.items():

                record[
                    f"{kind}_{output_col}"
                ] = weighted_mean(
                    group[source_col],
                    group["total_tests"]
                )

            records.append(record)

        summary = pd.DataFrame(records)

        base = base.merge(
            summary,
            on="commune",
            how="left",
            validate="one_to_one"
        )

        # Seuls les compteurs sont initialisés à zéro.
        # Les mesures de débit et de latence restent NaN
        # lorsqu'aucune mesure n'est disponible.
        count_columns = [
            f"{kind}_n_quarters",
            f"{kind}_n_sufficient_quarters",
            f"{kind}_total_tests",
            f"{kind}_total_devices_proxy",
            f"{kind}_total_tiles",
        ]

        for col in count_columns:
            base[col] = base[col].fillna(0)

        # Conversion des compteurs en entiers.
        base[count_columns] = base[count_columns].astype(int)

        status_col = f"{kind}_quality_status"

        base[status_col] = np.select(
            [
                base[f"{kind}_n_quarters"] == 0,
                base[f"{kind}_n_sufficient_quarters"] > 0,
            ],
            [
                "missing",
                "observed",
            ],
            default="low_sample"
        )

        base[f"flag_{kind}_speed"] = (
            base[status_col] != "observed"
        )

    base["mobile_tests_per_1000"] = np.nan

    if "pop_2024" in communes.columns:

        population = communes[
            ["code_commune", "pop_2024"]
        ].copy()

        base = base.merge(
            population,
            on="code_commune",
            how="left",
            validate="one_to_one"
        )

        valid = base["pop_2024"] > 0

        base.loc[
            valid,
            "mobile_tests_per_1000"
        ] = (
            base.loc[valid, "mobile_total_tests"]
            / base.loc[valid, "pop_2024"]
            * 1000
        )

    return base


# ============================================================
# 7. TENDANCE DES DEBITS MOBILES
# ============================================================

def calculate_mobile_trend(quarterly, summary):

    early = quarterly[
        (quarterly["type"] == "mobile")
        & (quarterly["year"] == 2025)
        & (quarterly["quarter"].isin([1, 2]))
    ]

    late = quarterly[
        (quarterly["type"] == "mobile")
        & (quarterly["year"] == 2026)
        & (quarterly["quarter"].isin([2, 3]))
    ]

    records = []

    for commune in summary["commune"]:

        e = early[early["commune"] == commune]
        l = late[late["commune"] == commune]

        early_value = weighted_mean(
            e["download_mbps_wmed"],
            e["total_tests"]
        )

        late_value = weighted_mean(
            l["download_mbps_wmed"],
            l["total_tests"]
        )

        trend = np.nan

        if (
            pd.notna(early_value)
            and pd.notna(late_value)
            and early_value > 0
        ):
            trend = (
                (late_value - early_value)
                / early_value
                * 100
            )

        records.append({
            "commune": commune,
            "mobile_dl_trend_pct": trend
        })

    trend_df = pd.DataFrame(records)

    return summary.merge(
        trend_df,
        on="commune",
        how="left",
        validate="one_to_one"
    )


# ============================================================
# 8. EMPREINTE DES MESURES OOKLA ET POPULATION
# ============================================================

def calculate_population_footprint(
    communes,
    summary
):

    print("\nCalcul de l'empreinte des mesures Ookla...")

    if not POP_GRID_FILE.exists():

        warnings.warn(
            "Grille de population absente : "
            "indicateurs d'empreinte non calculés."
        )

        summary["mobile_measured_pop_pct"] = np.nan
        summary["fixed_presence_pop_pct"] = np.nan

        return summary

    with rasterio.open(POP_GRID_FILE) as src:

        population = (
            src.read(1, masked=True)
            .astype("float64")
            .filled(np.nan)
        )

        transform = src.transform
        shape = population.shape
        raster_crs = src.crs

        communes_grid = communes.to_crs(raster_crs)

        shapes = [
            (geom, i + 1)
            for i, geom in enumerate(
                communes_grid.geometry
            )
            if geom is not None
        ]

        commune_index = rasterize(
            shapes,
            out_shape=shape,
            transform=transform,
            fill=0,
            dtype="int32"
        )

        valid_pop = (
            np.isfinite(population)
            & (population > 0)
            & (commune_index > 0)
        )

        pop_by_commune = np.bincount(
            commune_index[valid_pop],
            weights=population[valid_pop],
            minlength=len(communes) + 1
        )[1:]

        for kind in ["mobile", "fixed"]:

            tile_shapes = []

            for year, quarter in RECENT_PERIODS:

                file = (
                    INTERIM
                    / f"ookla_communes_{kind}_{year}_Q{quarter}.parquet"
                )

                if not file.exists():
                    continue

                df = pd.read_parquet(file)

                if not {"tile", "tests"}.issubset(df.columns):
                    continue

                df["tests"] = pd.to_numeric(
                    df["tests"],
                    errors="coerce"
                )

                df = df[df["tests"] > 0]

                for value in df["tile"].dropna().unique():

                    geom = read_tile_polygon(value)

                    if geom is not None:
                        tile_shapes.append((geom, 1))

            if not tile_shapes:

                summary[
                    f"{kind}_measured_pop_pct"
                    if kind == "mobile"
                    else "fixed_presence_pop_pct"
                ] = np.nan

                continue

            footprint = rasterize(
                tile_shapes,
                out_shape=shape,
                transform=transform,
                fill=0,
                dtype="uint8"
            )

            covered = (
                valid_pop
                & (footprint == 1)
            )

            covered_pop = np.bincount(
                commune_index[covered],
                weights=population[covered],
                minlength=len(communes) + 1
            )[1:]

            percentages = np.divide(
                covered_pop,
                pop_by_commune,
                out=np.full(len(communes), np.nan),
                where=pop_by_commune > 0
            ) * 100

            column = (
                "mobile_measured_pop_pct"
                if kind == "mobile"
                else "fixed_presence_pop_pct"
            )

            coverage_df = pd.DataFrame({
                "code_commune": communes["code_commune"],
                column: percentages
            })

            summary = summary.merge(
                coverage_df,
                on="code_commune",
                how="left",
                validate="one_to_one"
            )

    return summary


# ============================================================
# 9. OPENCELLID
# ============================================================

def aggregate_opencellid(
    communes,
    name_mapping
):

    print("\nTraitement OpenCellID...")

    if not OPENCELLID_FILE.exists():

        warnings.warn(
            "Fichier OpenCellID absent."
        )

        return pd.DataFrame({
            "code_commune": communes["code_commune"],
            "n_cells": np.nan,
            "n_lte_cells": np.nan,
            "n_umts_cells": np.nan,
            "n_gsm_cells": np.nan,
            "n_network_codes": np.nan,
            "n_operators_4g": np.nan,
            "sites_per_1000": np.nan,
            "sites_4g_per_1000": np.nan,
            "share_4g_sites_pct": np.nan,
        })

    df = pd.read_parquet(OPENCELLID_FILE)

    required = [
        "radio",
        "mcc",
        "net",
        "area",
        "cell",
        "unit",
        "lon",
        "lat",
        "name_fr",
    ]

    missing = [
        col for col in required
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Colonnes OpenCellID absentes : {missing}"
        )

    df["commune"] = df["name_fr"].apply(
        lambda x: canonical_commune(x, name_mapping)
    )

    unknown = df.loc[
        df["commune"].isna(),
        "name_fr"
    ].dropna().unique()

    if len(unknown):
        raise ValueError(
            "Communes OpenCellID non reconnues : "
            + ", ".join(map(str, unknown))
        )

    df["radio"] = (
        df["radio"]
        .astype(str)
        .str.upper()
        .str.strip()
    )

    df = df[
        df["radio"].isin(["GSM", "UMTS", "LTE"])
    ].copy()

    if "samples" in df.columns:
        df["samples"] = pd.to_numeric(df["samples"], errors="coerce")

    df = df.drop_duplicates(
        ["mcc", "net", "area", "cell", "unit"]
    )

    cell_counts = (
        df.groupby(["commune", "radio"])
        .size()
        .unstack(fill_value=0)
        .reset_index()
    )

    for radio in ["GSM", "UMTS", "LTE"]:

        if radio not in cell_counts.columns:
            cell_counts[radio] = 0

    network_counts = (
        df.groupby("commune")["net"]
        .nunique()
        .rename("n_network_codes")
        .reset_index()
    )

    cell_counts = cell_counts.merge(
        network_counts,
        on="commune",
        how="left"
    )

    cell_counts["n_cells"] = (
        cell_counts["GSM"]
        + cell_counts["UMTS"]
        + cell_counts["LTE"]
    )

    cell_counts["n_lte_cells"] = cell_counts["LTE"]
    cell_counts["n_umts_cells"] = cell_counts["UMTS"]
    cell_counts["n_gsm_cells"] = cell_counts["GSM"]

    result = communes[
        ["code_commune", "commune"]
    ].merge(
        cell_counts,
        on="commune",
        how="left",
        validate="one_to_one"
    )

    count_columns = [
        "n_cells",
        "n_lte_cells",
        "n_umts_cells",
        "n_gsm_cells",
        "n_network_codes",
    ]

    result[count_columns] = (
        result[count_columns].fillna(0)
    )

    result["n_operators_4g"] = np.nan

    # net représente un code réseau, pas nécessairement
    # un opérateur identifié et validé.

    result["sites_per_1000"] = np.nan
    result["sites_4g_per_1000"] = np.nan
    result["share_4g_sites_pct"] = np.nan

    return result[
        [
            "code_commune",
            "n_cells",
            "n_lte_cells",
            "n_umts_cells",
            "n_gsm_cells",
            "n_network_codes",
            "n_operators_4g",
            "sites_per_1000",
            "sites_4g_per_1000",
            "share_4g_sites_pct",
        ]
    ]


# ============================================================
# 10. CONTEXTE ANRT
# ============================================================

def export_anrt_context():

    print("\nTraitement des indicateurs ANRT...")

    if not ANRT_FILE.exists():

        warnings.warn(
            "Fichier ANRT absent : "
            "contexte ANRT non exporté."
        )

        return

    df = pd.read_csv(
        ANRT_FILE,
        sep=";",
        encoding="utf-8-sig"
    )

    required = [
        "indicateur",
        "annee",
        "niveau",
        "population_reference",
        "valeur_pct",
        "source",
    ]

    missing = [
        col for col in required
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Colonnes ANRT absentes : {missing}"
        )

    output = (
        PROCESSED
        / "connectivity_anrt_context.csv"
    )

    df.to_csv(
        output,
        index=False,
        encoding="utf-8-sig"
    )

    print("Contexte ANRT exporté :", output)


# ============================================================
# 11. EXPORT ET VALIDATION
# ============================================================

def save_outputs(
    quarterly,
    summary
):

    PROCESSED.mkdir(
        parents=True,
        exist_ok=True
    )

    quarterly_file = (
        PROCESSED
        / "connectivity_ookla_quarterly.csv"
    )

    summary_file = (
        PROCESSED
        / "connectivity_communes.csv"
    )

    quarterly.to_csv(
        quarterly_file,
        index=False,
        encoding="utf-8-sig"
    )

    summary.to_csv(
        summary_file,
        index=False,
        encoding="utf-8-sig"
    )

    print("\n========== VALIDATION ==========")

    print(
        "Communes dans le résultat :",
        len(summary)
    )

    print(
        "Codes communaux uniques :",
        summary["code_commune"].nunique()
    )

    print(
        "Lignes Ookla trimestrielles :",
        len(quarterly)
    )

    if len(summary) != EXPECTED_COMMUNES:
        raise ValueError(
            "Le résultat final ne contient pas 146 communes."
        )

    if summary["code_commune"].nunique() != EXPECTED_COMMUNES:
        raise ValueError(
            "Les codes communaux ne sont pas tous uniques."
        )

    if len(quarterly) != (
        EXPECTED_COMMUNES * EXPECTED_OOKLA_FILES
    ):
        raise ValueError(
            "Nombre incorrect de lignes trimestrielles."
        )

    print("Validation réussie.")

    print("\nFichiers créés :")
    print(quarterly_file)
    print(summary_file)


# ============================================================
# 12. PROGRAMME PRINCIPAL
# ============================================================

def main():

    print("\n========== CONNECTIVITE TTA ==========\n")

    communes, name_mapping = load_commune_reference()

    data = load_ookla_files(name_mapping)

    quarterly = build_quarterly_table(
        communes,
        data
    )

    summary = aggregate_recent_period(
        quarterly,
        communes
    )

    summary = calculate_mobile_trend(
        quarterly,
        summary
    )

    summary = calculate_population_footprint(
        communes,
        summary
    )

    opencellid = aggregate_opencellid(
        communes,
        name_mapping
    )

    summary = summary.merge(
        opencellid,
        on="code_commune",
        how="left",
        validate="one_to_one"
    )

    export_anrt_context()

    save_outputs(
        quarterly,
        summary
    )

    print("\n========== FIN DU TRAITEMENT ==========\n")


if __name__ == "__main__":
    main()
