
from pathlib import Path
import sys
import time
import requests
import pandas as pd
import geopandas as gpd
import pyarrow as pa
import pyarrow.parquet as pq
import pyarrow.compute as pc

# ============================================================
# IMPORTS DU PROJET
# ============================================================

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import RAW, INTERIM, TTA_BBOX
from src.utils import load_communes


# ============================================================
# 1. CONFIGURATION
# ============================================================

DOWNLOAD_DIR = RAW / "ookla"
DOWNLOAD_FILE = DOWNLOAD_DIR / "ookla_download_tmp.parquet"

DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
INTERIM.mkdir(parents=True, exist_ok=True)

YEARS_QUARTERS = [
    (2025, 1),
    (2025, 2),
    (2025, 3),
    (2025, 4),
    (2026, 1),
    (2026, 2),
    (2026, 3),
]

TYPES = ["mobile", "fixed"]

MIN_LON, MIN_LAT, MAX_LON, MAX_LAT = TTA_BBOX


# ============================================================
# 2. CONSTRUIRE LES CHEMINS
# ============================================================

def get_paths(kind, year, quarter):

    suffix = f"{kind}_{year}_Q{quarter}"

    return {
        "region": INTERIM / f"ookla_region_{suffix}.parquet",
        "joined": INTERIM / f"ookla_communes_{suffix}.parquet",
        "stats": INTERIM / f"ookla_stats_{suffix}.csv",
        "quality": INTERIM / f"ookla_quality_{suffix}.csv",
        "done": INTERIM / f"ookla_done_{suffix}.txt",
    }


# ============================================================
# 3. CONSTRUIRE L'URL
# ============================================================

def build_url(kind, year, quarter):

    months = {
        1: "01",
        2: "04",
        3: "07",
        4: "10",
    }

    month = months[quarter]

    filename = (
        f"{year}-{month}-01_performance_{kind}_tiles.parquet"
    )

    return (
        "https://ookla-open-data.s3.amazonaws.com/"
        f"parquet/performance/type={kind}/"
        f"year={year}/quarter={quarter}/{filename}"
    )



# ============================================================
# 4. TELECHARGEMENT SECURISE AVEC NOUVELLES TENTATIVES
# ============================================================

def download_file(url):

    print("\nTéléchargement :", url)

    for attempt in range(1, 5):

        DOWNLOAD_FILE.unlink(missing_ok=True)

        try:

            print(f"\nTentative {attempt}/4")

            with requests.get(
                url,
                stream=True,
                timeout=(30, 300)
            ) as response:

                response.raise_for_status()

                total = int(
                    response.headers.get(
                        "content-length", 0
                    )
                )

                downloaded = 0

                with open(DOWNLOAD_FILE, "wb") as file:

                    for chunk in response.iter_content(
                        chunk_size=1024 * 1024
                    ):

                        if chunk:
                            file.write(chunk)
                            downloaded += len(chunk)

                            if total:
                                percent = (
                                    downloaded * 100 / total
                                )

                                print(
                                    f"\rProgression : {percent:.1f} %",
                                    end=""
                                )

            # Vérifier la taille du fichier
            actual_size = DOWNLOAD_FILE.stat().st_size

            if total and actual_size != total:
                raise IOError(
                    "Téléchargement incomplet : taille incorrecte."
                )

            print("\nTéléchargement terminé.")
            return

        except Exception as error:

            DOWNLOAD_FILE.unlink(missing_ok=True)

            print("\nErreur de téléchargement :", error)

            if attempt < 4:

                wait = attempt * 15

                print(
                    f"Nouvelle tentative dans {wait} secondes..."
                )

                time.sleep(wait)

            else:

                raise RuntimeError(
                    "Échec du téléchargement après 4 tentatives."
                ) from error



# ============================================================
# 5. EXTRACTION DE LA ZONE TTA
# ============================================================

def extract_bbox(source, destination):

    print("\nExtraction de la zone TTA...")

    parquet_file = pq.ParquetFile(source)

    writer = None
    total_rows = 0
    selected_rows = 0

    try:

        for batch in parquet_file.iter_batches(
            batch_size=100_000
        ):

            total_rows += batch.num_rows

            x = batch.column(
                batch.schema.get_field_index("tile_x")
            )

            y = batch.column(
                batch.schema.get_field_index("tile_y")
            )

            mask = pc.and_(
                pc.and_(
                    pc.greater_equal(x, MIN_LON),
                    pc.less_equal(x, MAX_LON)
                ),
                pc.and_(
                    pc.greater_equal(y, MIN_LAT),
                    pc.less_equal(y, MAX_LAT)
                )
            )

            filtered = batch.filter(mask)

            if filtered.num_rows > 0:

                if writer is None:
                    writer = pq.ParquetWriter(
                        destination,
                        parquet_file.schema_arrow
                    )

                writer.write_batch(filtered)

                selected_rows += filtered.num_rows

    finally:

        if writer is not None:
            writer.close()

    if writer is None:

        empty_table = pa.Table.from_batches(
            [],
            schema=parquet_file.schema_arrow
        )

        pq.write_table(empty_table, destination)

    print("Lignes examinées :", total_rows)
    print("Tuiles dans la zone TTA :", selected_rows)

    return selected_rows


# ============================================================
# 6. RATTACHEMENT AUX COMMUNES
# ============================================================

def assign_communes(region_file):

    print("\nRattachement aux communes...")

    df = pd.read_parquet(region_file)

    if df.empty:
        return pd.DataFrame()

    points = gpd.GeoDataFrame(
        df,
        geometry=gpd.points_from_xy(
            df["tile_x"],
            df["tile_y"]
        ),
        crs="EPSG:4326"
    )

    communes = load_communes(require_codes=False)

    communes = communes.to_crs("EPSG:4326")

    if "name" not in communes.columns:
        raise ValueError(
            "La colonne name est absente du fichier des communes."
        )

    communes = communes[
        ["name", "geometry"]
    ].copy()

    communes = communes.rename(
        columns={"name": "commune"}
    )

    joined = gpd.sjoin(
        points,
        communes,
        how="inner",
        predicate="within"
    )

    joined = joined.drop(
        columns=["index_right"],
        errors="ignore"
    )

    print("Tuiles dans la zone :", len(points))
    print("Tuiles associées :", len(joined))
    print(
        "Communes avec observations :",
        joined["commune"].nunique()
    )

    return joined


# ============================================================
# 7. MOYENNE PONDEREE
# ============================================================

def weighted_mean(group, column):

    valid = group[
        group[column].notna()
        & group["tests"].notna()
        & (group["tests"] > 0)
    ]

    if valid.empty:
        return float("nan")

    return (
        valid[column] * valid["tests"]
    ).sum() / valid["tests"].sum()


# ============================================================
# 8. AGREGATION ET QUALITE
# ============================================================

def aggregate_communes(joined, kind, year, quarter):

    if joined.empty:
        return pd.DataFrame(), pd.DataFrame()

    df = joined.copy()

    df = df[
        df["tests"].notna()
        & (df["tests"] > 0)
    ].copy()

    if df.empty:
        return pd.DataFrame(), pd.DataFrame()

    df["download_mbps"] = (
        df["avg_d_kbps"] / 1000
    )

    df["upload_mbps"] = (
        df["avg_u_kbps"] / 1000
    )

    rows = []

    for commune, group in df.groupby("commune"):

        rows.append({

            "commune": commune,

            "n_tiles": len(group),

            "total_tests": group["tests"].sum(),

            "total_devices_proxy": group["devices"].sum(),

            "download_mbps_wmed": weighted_mean(
                group, "download_mbps"
            ),

            "upload_mbps_wmed": weighted_mean(
                group, "upload_mbps"
            ),

            "latency_ms_wmed": weighted_mean(
                group, "avg_lat_ms"
            ),
        })

    stats = pd.DataFrame(rows)

    stats["type"] = kind
    stats["year"] = year
    stats["quarter"] = quarter

    stats["sufficient_sample"] = (
        (stats["total_tests"] >= 30)
        & (stats["total_devices_proxy"] >= 10)
    )

    stats["quality_status"] = stats[
        "sufficient_sample"
    ].map({
        True: "sufficient",
        False: "low_sample"
    })

    quality = stats[
        [
            "commune",
            "n_tiles",
            "total_tests",
            "total_devices_proxy",
            "sufficient_sample",
            "quality_status",
            "type",
            "year",
            "quarter"
        ]
    ].copy()

    return stats, quality


# ============================================================
# 9. SAUVEGARDE DES TABLEAUX
# ============================================================

def save_csv_safe(df, destination):

    temporary = destination.with_name(
        destination.stem + "_tmp.csv"
    )

    df.to_csv(
        temporary,
        index=False,
        encoding="utf-8-sig"
    )

    temporary.replace(destination)


def update_global_csv():

    stats_files = sorted(
        INTERIM.glob("ookla_stats_*.csv")
    )

    quality_files = sorted(
        INTERIM.glob("ookla_quality_*.csv")
    )

    if stats_files:

        all_stats = pd.concat(
            [
                pd.read_csv(file)
                for file in stats_files
            ],
            ignore_index=True
        )

        save_csv_safe(
            all_stats,
            INTERIM / "ookla_all_communes_stats.csv"
        )

    if quality_files:

        all_quality = pd.concat(
            [
                pd.read_csv(file)
                for file in quality_files
            ],
            ignore_index=True
        )

        save_csv_safe(
            all_quality,
            INTERIM / "ookla_all_communes_quality.csv"
        )

    print("\nSauvegarde globale actualisée.")


# ============================================================
# 10. TRAITEMENT D'UN FICHIER
# ============================================================

def process_one(kind, year, quarter):

    paths = get_paths(kind, year, quarter)

    suffix = f"{kind.upper()} - {year} Q{quarter}"

    print("\n" + "=" * 65)
    print("TRAITEMENT :", suffix)
    print("=" * 65)

    # --------------------------------------------------------
    # Vérifier si le traitement est déjà terminé
    # --------------------------------------------------------

    if (
        paths["done"].exists()
        and paths["stats"].exists()
        and paths["quality"].exists()
    ):

        print("Déjà traité : résultats conservés.")
        print("Passage au fichier suivant.")

        return (
            pd.read_csv(paths["stats"]),
            pd.read_csv(paths["quality"])
        )

    # --------------------------------------------------------
    # Réutiliser le fichier communal s'il existe
    # --------------------------------------------------------

    if paths["joined"].exists():

        print("Fichier communal existant détecté.")
        print("Réutilisation sans nouveau téléchargement.")

        joined = pd.read_parquet(paths["joined"])

    else:

        # ----------------------------------------------------
        # Réutiliser le fichier régional s'il existe
        # ----------------------------------------------------

        if paths["region"].exists():

            print("Fichier régional existant détecté.")

        else:

            # ------------------------------------------------
            # Télécharger et extraire
            # ------------------------------------------------

            url = build_url(kind, year, quarter)

            download_file(url)

            try:

                n_tiles = extract_bbox(
                    DOWNLOAD_FILE,
                    paths["region"]
                )

            finally:

                DOWNLOAD_FILE.unlink(missing_ok=True)

            if n_tiles == 0:

                print("Aucune tuile dans la zone TTA.")

                empty_stats = pd.DataFrame()
                empty_quality = pd.DataFrame()

                return empty_stats, empty_quality

        # ----------------------------------------------------
        # Association aux communes
        # ----------------------------------------------------

        joined = assign_communes(paths["region"])

        if joined.empty:

            print("Aucune tuile associée aux communes.")

            return pd.DataFrame(), pd.DataFrame()

        joined.to_parquet(
            paths["joined"],
            index=False
        )

    # --------------------------------------------------------
    # Agrégation et contrôle qualité
    # --------------------------------------------------------

    stats, quality = aggregate_communes(
        joined,
        kind,
        year,
        quarter
    )

    if stats.empty:

        print("Aucune mesure exploitable.")

        return stats, quality

    print("\nCommunes mesurées :", len(stats))

    print(
        "Échantillons suffisants :",
        int(stats["sufficient_sample"].sum())
    )

    print(
        "Échantillons faibles :",
        int((~stats["sufficient_sample"]).sum())
    )

    # --------------------------------------------------------
    # Sauvegarder les résultats individuels
    # --------------------------------------------------------

    save_csv_safe(stats, paths["stats"])

    save_csv_safe(quality, paths["quality"])

    # --------------------------------------------------------
    # Marquer le traitement comme terminé
    # --------------------------------------------------------

    paths["done"].write_text(
        "Traitement terminé avec succès.",
        encoding="utf-8"
    )

    # --------------------------------------------------------
    # Actualiser les fichiers globaux
    # --------------------------------------------------------

    update_global_csv()

    print("\nRésultats sauvegardés.")
    print("Fichier communal :", paths["joined"])
    print("Statistiques :", paths["stats"])
    print("Qualité :", paths["quality"])

    return stats, quality


# ============================================================
# 11. LANCEMENT DES 14 TRAITEMENTS
# ============================================================

def main():

    total = len(YEARS_QUARTERS) * len(TYPES)

    current = 0
    errors = []

    for year, quarter in YEARS_QUARTERS:

        for kind in TYPES:

            current += 1

            print(
                f"\nJEU DE DONNEES {current}/{total}"
            )

            try:

                process_one(
                    kind,
                    year,
                    quarter
                )

            except Exception as error:

                print("\nERREUR pendant le traitement :")
                print(kind, year, "Q", quarter)
                print(type(error).__name__, ":", error)

                errors.append(
                    f"{kind}_{year}_Q{quarter}: {error}"
                )

                DOWNLOAD_FILE.unlink(missing_ok=True)

                print(
                    "\nLe traitement continue avec le fichier suivant."
                )

    # --------------------------------------------------------
    # BILAN FINAL
    # --------------------------------------------------------

    print("\n" + "=" * 65)
    print("BILAN DU TRAITEMENT OOKLA")
    print("=" * 65)

    completed = len(
        list(INTERIM.glob("ookla_done_*.txt"))
    )

    print("Fichiers terminés :", completed, "/", total)

    if errors:

        print("\nFichiers en erreur :")

        for error in errors:
            print("-", error)

        print(
            "\nTu peux relancer le script après correction."
        )

    else:

        print("\nLes 14 traitements sont terminés.")

    update_global_csv()


if __name__ == "__main__":
    main()
