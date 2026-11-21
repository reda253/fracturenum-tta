
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]

source = (
    ROOT / "data" / "raw" / "ookla"
    / "sample_fixed_2025_Q1.parquet"
)

output = (
    ROOT / "data" / "interim"
    / "ookla_sample_fixed_2025_Q1_bbox.parquet"
)

# Bounding box de Tanger-Tétouan-Al Hoceïma
MIN_LON, MIN_LAT, MAX_LON, MAX_LAT = (
    -6.39, 34.39, -3.69, 36.04
)

columns = [
    "quadkey",
    "tile",
    "tile_x",
    "tile_y",
    "avg_d_kbps",
    "avg_u_kbps",
    "avg_lat_ms",
    "avg_lat_down_ms",
    "avg_lat_up_ms",
    "tests",
    "devices",
]

parquet = pq.ParquetFile(source)
writer = None
total_before = 0
total_after = 0

print("\n=== EXTRACTION OOKLA FIXED TTA ===")

for batch in parquet.iter_batches(
    batch_size=200_000,
    columns=columns
):
    df = batch.to_pandas()
    total_before += len(df)

    mask = (
        df["tile_x"].between(MIN_LON, MAX_LON)
        & df["tile_y"].between(MIN_LAT, MAX_LAT)
    )

    regional = df.loc[mask].copy()
    total_after += len(regional)

    if not regional.empty:
        table = pa.Table.from_pandas(
            regional,
            preserve_index=False
        )

        if writer is None:
            writer = pq.ParquetWriter(output, table.schema)

        writer.write_table(table)

if writer is not None:
    writer.close()

print("\nLignes examinées :", total_before)
print("Tuiles dans la bbox :", total_after)
print("Fichier créé :", output)

if total_after == 0:
    print("ATTENTION : aucune tuile trouvée.")
else:
    print("Extraction terminée.")
