
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]

CSV_FILE = ROOT / "data/processed/connectivity_communes.csv"
GPKG_FILE = ROOT / "data/processed/communes_ref.gpkg"
OUT_DIR = ROOT / "data/processed/qa_connectivity"

NUMERIC_MAPS = {
    "mobile_dl_mbps_wmed": (
        "Débit descendant mobile médian pondéré",
        "Mbit/s",
    ),
    "mobile_ul_mbps_wmed": (
        "Débit montant mobile médian pondéré",
        "Mbit/s",
    ),
    "mobile_lat_ms_wmed": (
        "Latence mobile médiane pondérée",
        "ms",
    ),
    "fixed_dl_mbps_wmed": (
        "Débit descendant fixe médian pondéré",
        "Mbit/s",
    ),
    "fixed_presence_pop_pct": (
        "Population dans les tuiles avec tests fixes",
        "%",
    ),
    "mobile_measured_pop_pct": (
        "Population dans les tuiles avec tests mobiles",
        "%",
    ),
    "mobile_tests_per_1000": (
        "Tests mobiles pour 1 000 habitants",
        "tests / 1 000 habitants",
    ),
    "mobile_dl_trend_pct": (
        "Évolution du débit descendant mobile",
        "%",
    ),
}

FLAG_MAPS = {
    "flag_mobile_speed": "Qualité de l'échantillon mobile",
    "flag_fixed_speed": "Qualité de l'échantillon fixe",
}


def normalize_code(series):
    return (
        series.astype("string")
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
    )


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print("[QA] Lecture des données...")
    data = pd.read_csv(CSV_FILE)
    communes = gpd.read_file(GPKG_FILE)

    data["code_commune"] = normalize_code(data["code_commune"])
    communes["code_commune"] = normalize_code(
        communes["code_commune"]
    )

    if data["code_commune"].duplicated().any():
        raise ValueError("Codes communes dupliqués dans le CSV.")

    if communes["code_commune"].duplicated().any():
        raise ValueError("Codes communes dupliqués dans le GPKG.")

    merged = communes.merge(
        data,
        on="code_commune",
        how="left",
        validate="one_to_one",
        indicator=True,
    )

    unmatched = merged["_merge"] != "both"

    print(f"[QA] Communes géographiques : {len(communes)}")
    print(f"[QA] Communes dans le CSV : {len(data)}")
    print(f"[QA] Communes associées : {(~unmatched).sum()}")
    print(f"[QA] Communes sans correspondance : {unmatched.sum()}")

    if unmatched.any():
        print(
            merged.loc[unmatched, "code_commune"].to_list()
        )
        raise ValueError(
            "La jointure n'est pas complète. "
            "Vérifier les codes avant de produire les cartes."
        )

    merged = gpd.GeoDataFrame(
        merged.drop(columns="_merge"),
        geometry="geometry",
        crs=communes.crs,
    )

    if merged.crs is None:
        raise ValueError("Le système de coordonnées est absent.")

    print("[QA] Production des 8 cartes numériques...")

    for column, (title, unit) in NUMERIC_MAPS.items():
        fig, ax = plt.subplots(figsize=(10, 9))

        merged.plot(
            column=column,
            ax=ax,
            cmap="viridis",
            legend=True,
            edgecolor="white",
            linewidth=0.25,
            missing_kwds={
                "color": "lightgrey",
                "edgecolor": "white",
                "label": "Donnée manquante",
            },
            legend_kwds={
                "label": unit,
                "orientation": "horizontal",
                "shrink": 0.7,
                "pad": 0.04,
            },
        )

        missing = int(merged[column].isna().sum())

        ax.set_title(
            f"{title}\n"
            f"Communes : {len(merged)} | "
            f"Valeurs manquantes : {missing}",
            fontsize=12,
        )
        ax.set_axis_off()

        fig.tight_layout()
        output = OUT_DIR / f"{column}.png"
        fig.savefig(output, dpi=200, bbox_inches="tight")
        plt.close(fig)

        print(f"[QA] Carte créée : {output.name}")

    print("[QA] Production des 2 cartes de qualité...")

    for column, title in FLAG_MAPS.items():
        fig, ax = plt.subplots(figsize=(10, 9))

        merged.plot(
            column=column,
            ax=ax,
            categorical=True,
            legend=True,
            cmap="Set2",
            edgecolor="white",
            linewidth=0.25,
            missing_kwds={
                "color": "lightgrey",
                "edgecolor": "white",
                "label": "Non renseigné",
            },
            legend_kwds={"title": "Qualité"},
        )

        ax.set_title(title, fontsize=13)
        ax.set_axis_off()

        fig.tight_layout()
        output = OUT_DIR / f"{column}.png"
        fig.savefig(output, dpi=200, bbox_inches="tight")
        plt.close(fig)

        print(f"[QA] Carte créée : {output.name}")

    print(f"\n[QA] Terminé : {OUT_DIR}")
    print(f"[QA] Nombre de cartes : "
          f"{len(NUMERIC_MAPS) + len(FLAG_MAPS)}")


if __name__ == "__main__":
    main()
