
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

source = (
    ROOT / "data" / "interim"
    / "ookla_sample_fixed_2025_Q1_communes.parquet"
)

output = (
    ROOT / "data" / "interim"
    / "ookla_sample_fixed_2025_Q1_quality.csv"
)

df = pd.read_parquet(source)

# Ne conserver que les mesures ayant au moins un test
df = df[df["tests"] > 0].copy()

# Statistiques par commune
quality = (
    df.groupby("commune")
    .agg(
        n_tiles=("quadkey", "count"),
        total_tests=("tests", "sum"),
        total_devices_proxy=("devices", "sum")
    )
    .reset_index()
)

# Vérification des seuils de qualité
quality["sufficient_sample"] = (
    (quality["total_tests"] >= 30)
    & (quality["total_devices_proxy"] >= 10)
)

quality["quality_status"] = quality[
    "sufficient_sample"
].map({
    True: "sufficient",
    False: "low_sample"
})

print("\n=== QUALITE DES DONNEES OOKLA FIXED ===")
print("Communes mesurées :", len(quality))

print(
    "Communes avec échantillon suffisant :",
    quality["sufficient_sample"].sum()
)

print(
    "Communes avec échantillon faible :",
    (~quality["sufficient_sample"]).sum()
)

print("\n=== REPARTITION DES TESTS ===")
print(
    quality["total_tests"]
    .describe()
    .round(2)
)

print("\n=== 15 COMMUNES AVEC LE PLUS DE TESTS ===")
print(
    quality.sort_values(
        "total_tests", ascending=False
    ).head(15).to_string(index=False)
)

quality.to_csv(
    output,
    index=False,
    encoding="utf-8-sig"
)

print("\nRapport enregistré :", output)
