
from pathlib import Path
import pandas as pd
import geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]

input_file = (
    ROOT / "data" / "interim"
    / "ookla_sample_fixed_2025_Q1_bbox.parquet"
)

communes_file = (
    ROOT / "data" / "interim"
    / "osm_communes_tta.gpkg"
)

output_file = (
    ROOT / "data" / "interim"
    / "ookla_sample_fixed_2025_Q1_communes.parquet"
)

print("\n=== RATTACHEMENT OOKLA FIXED AUX COMMUNES ===")

# Charger les tuiles Fixed
df = pd.read_parquet(input_file)

# Transformer les centres des tuiles en points géographiques
points = gpd.GeoDataFrame(
    df,
    geometry=gpd.points_from_xy(
        df["tile_x"],
        df["tile_y"]
    ),
    crs="EPSG:4326"
)

# Charger les 146 communes
communes = gpd.read_file(communes_file)

print("Nombre de communes :", len(communes))
print("Nombre de tuiles :", len(points))

# Harmoniser les systèmes de coordonnées
communes = communes.to_crs("EPSG:4326")

# Vérifier le nom de la colonne des communes
print("\nColonnes des communes :")
print(communes.columns.tolist())

# Identifier la colonne contenant les noms
commune_col = (
    "nom_commune"
    if "nom_commune" in communes.columns
    else "name"
    if "name" in communes.columns
    else None
)

if commune_col is None:
    raise ValueError(
        "Colonne du nom de commune introuvable."
    )

communes = communes[[commune_col, "geometry"]].rename(
    columns={commune_col: "commune"}
)

# Jointure spatiale : centre de tuile dans polygone
result = gpd.sjoin(
    points,
    communes,
    how="left",
    predicate="within"
)

# Statistiques
assigned = result["commune"].notna().sum()
unassigned = result["commune"].isna().sum()

print("\n=== RESULTATS FIXED ===")
print("Tuiles rattachées :", assigned)
print("Tuiles non rattachées :", unassigned)
print("Communes couvertes :",
      result["commune"].nunique())

print("\nNombre de tuiles par commune :")
print(
    result.groupby("commune").size()
    .sort_values(ascending=False)
    .head(15)
)

# Enregistrer sans modifier le fichier Mobile
result.to_parquet(output_file, index=False)

print("\nFichier enregistré :", output_file)
