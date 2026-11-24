
import pandas as pd
import geopandas as gpd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

RAW_FILE = ROOT / "data" / "raw" / "opencellid" / "604.csv.gz"
COMMUNES_FILE = ROOT / "data" / "interim" / "osm_communes_tta.gpkg"
OUTPUT_FILE = ROOT / "data" / "interim" / "opencellid_tta.parquet"

COLS = [
    "radio", "mcc", "net", "area", "cell", "unit",
    "lon", "lat", "range", "samples", "changeable",
    "created", "updated", "averageSignal"
]

print("\n=== 1. LECTURE DU FICHIER ===")
df = pd.read_csv(
    RAW_FILE, compression="gzip", header=None, names=COLS
)
print("Nombre de cellules au Maroc :", len(df))
print("\nTechnologies :")
print(df["radio"].value_counts())

print("\n=== 2. VERIFICATION DES DONNEES ===")
df["date_updated"] = pd.to_datetime(
    df["updated"], unit="s", utc=True, errors="coerce"
)
print("Dernière mise à jour :", df["date_updated"].max())
print("Coordonnées manquantes :", df[["lon", "lat"]].isna().any(axis=1).sum())

print("\n=== 3. CHARGEMENT DES 146 COMMUNES ===")
communes = gpd.read_file(COMMUNES_FILE)
if len(communes) != 146:
    raise ValueError(f"146 communes attendues, {len(communes)} trouvées.")

communes = communes[["name_fr", "geometry"]].to_crs("EPSG:4326")
print("Communes chargées :", len(communes))

print("\n=== 4. EXTRACTION DE LA REGION TTA ===")
df = df.dropna(subset=["lon", "lat"]).copy()

points = gpd.GeoDataFrame(
    df,
    geometry=gpd.points_from_xy(df["lon"], df["lat"]),
    crs="EPSG:4326"
)

regional = gpd.sjoin(
    points, communes, how="inner", predicate="within"
)
regional = regional.drop(columns=["index_right"], errors="ignore")

print("Cellules dans la région :", len(regional))
print("\nCellules par technologie :")
print(regional["radio"].value_counts())

print("\nCellules par commune :")
print(regional.groupby("name_fr").size().sort_values(ascending=False))

print("\n=== 5. ENREGISTREMENT ===")
regional.to_parquet(OUTPUT_FILE, index=False)
print("Fichier créé :", OUTPUT_FILE)
print("Nombre de lignes enregistrées :", len(regional))
print("\n=== TERMINE ===")
