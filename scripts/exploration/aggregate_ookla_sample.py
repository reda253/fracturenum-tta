
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

source = (
    ROOT / "data" / "interim"
    / "ookla_sample_fixed_2025_Q1_communes.parquet"
)

output = (
    ROOT / "data" / "interim"
    / "ookla_sample_fixed_2025_Q1_stats.csv"
)

df = pd.read_parquet(source)

# Ne conserver que les mesures ayant au moins un test
df = df[df["tests"] > 0].copy()

# Convertir les débits de Kbps en Mbps
df["download_mbps"] = df["avg_d_kbps"] / 1000
df["upload_mbps"] = df["avg_u_kbps"] / 1000

# Moyennes pondérées par le nombre de tests
def weighted_average(group, column):
    return (
        (group[column] * group["tests"]).sum()
        / group["tests"].sum()
    )

stats = (
    df.groupby("commune")
    .apply(
        lambda g: pd.Series({
            "n_tiles": len(g),
            "total_tests": g["tests"].sum(),
            "download_mbps": weighted_average(
                g, "download_mbps"
            ),
            "upload_mbps": weighted_average(
                g, "upload_mbps"
            ),
            "latency_ms": weighted_average(
                g, "avg_lat_ms"
            ),
        }),
        include_groups=False
    )
    .reset_index()
)

stats = stats.sort_values(
    "download_mbps",
    ascending=True
)

stats.to_csv(output, index=False, encoding="utf-8-sig")

print("\n=== STATISTIQUES OOKLA FIXED PAR COMMUNE ===")
print("Communes mesurées :", len(stats))
print("\nCommunes avec les débits descendants les plus faibles :")
print(stats.head(10).to_string(index=False))

print("\nCommunes avec les débits descendants les plus élevés :")
print(stats.tail(10).sort_values(
    "download_mbps",
    ascending=False
).to_string(index=False))

print("\nFichier enregistré :", output)
