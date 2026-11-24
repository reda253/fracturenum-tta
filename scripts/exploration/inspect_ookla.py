
import pyarrow.parquet as pq
from pathlib import Path
file = Path("data/raw/ookla/sample_fixed_2025_Q1.parquet")

print("\n=== INSPECTION DU FICHIER OOKLA ===")

if not file.exists():
    raise FileNotFoundError(file)

parquet = pq.ParquetFile(file)

print("\nNombre de lignes :", parquet.metadata.num_rows)
print("Nombre de colonnes :", parquet.metadata.num_columns)
print("Nombre de row groups :", parquet.metadata.num_row_groups)

print("\n=== COLONNES ET TYPES ===")
print(parquet.schema)

print("\n=== PREMIERES LIGNES ===")
table = parquet.read_row_group(0).slice(0, 5)
print(table.to_pandas().to_string(index=False))
