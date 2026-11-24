
import subprocess
import re
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

quarters = [
    (2025, 1, "2025-01-01"),
    (2025, 2, "2025-04-01"),
    (2025, 3, "2025-07-01"),
    (2025, 4, "2025-10-01"),
    (2026, 1, "2026-01-01"),
    (2026, 2, "2026-04-01"),
    (2026, 3, "2026-07-01"),
]

results = []

print("\n=== VERIFICATION OOKLA AVEC CURL ===\n")

for year, quarter, date in quarters:
    for network_type in ["mobile", "fixed"]:

        filename = f"{date}_performance_{network_type}_tiles.parquet"

        url = (
            "https://ookla-open-data.s3.amazonaws.com/parquet/"
            f"performance/type={network_type}/year={year}/"
            f"quarter={quarter}/{filename}"
        )

        try:
            result = subprocess.run(
                [
                    "curl.exe", "-sS", "-I", "-L",
                    "--max-time", "40",
                    "-w", "\n__STATUS__:%{http_code}\n",
                    url
                ],
                capture_output=True,
                text=True,
                timeout=45
            )

            output = result.stdout + "\n" + result.stderr

            match = re.search(r"__STATUS__:(\d{3})", output)
            status = int(match.group(1)) if match else "ERREUR"

            sizes = re.findall(
                r"Content-Length:\s*(\d+)",
                output,
                flags=re.IGNORECASE
            )

            size_mb = (
                round(int(sizes[-1]) / (1024 * 1024), 2)
                if sizes else None
            )

            if result.returncode != 0 and status == "ERREUR":
                print("Détail erreur :", output[:300])

        except Exception as e:
            status = "ERREUR"
            size_mb = None
            print("Erreur :", e)

        results.append({
            "year": year,
            "quarter": quarter,
            "type": network_type,
            "status": status,
            "size_MB": size_mb,
            "url": url
        })

        print(
            f"{year} Q{quarter} | {network_type:6} | "
            f"HTTP {status} | {size_mb} MB"
        )

df = pd.DataFrame(results)

output = ROOT / "data" / "interim" / "ookla_availability.csv"
df.to_csv(output, index=False)

print("\n=== BILAN ===")
print("Fichiers accessibles :", (df["status"] == 200).sum(), "/ 14")
print("Fichiers à vérifier :", (df["status"] != 200).sum(), "/ 14")
print("Rapport :", output)
