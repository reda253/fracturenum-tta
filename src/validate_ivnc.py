"""Commune-level external validation of the IVNC (plan_index.md §5.9).

``src.index`` validates the IVNC at province level: 8 points against the HCP
provincial internet-use rates. This module adds the commune-level test, on
146 points, against the HCP measures received from the Datathon organizers
(``supplements`` layer):

* ``comm_deprived_2024_pct``: share deprived of means of communication (MPI
  asset indicator). **Independent**: no IVNC input comes from it, so it is the
  cleanest external test.
* ``poverty_2024_pct`` and ``mpi_2024``: multidimensional poverty. **Not
  independent**: the MPI shares dimensions with axes B and C (schooling,
  water, housing), so part of the agreement is built in.
* ``internet_use_est_pct``: our small-area estimate. Built from the same
  education and urban/rural structure as axes B and C: context only.

Outputs
-------
data/processed/ivnc_validation_communes.csv   Spearman rho, bootstrap 95% CI,
                                              p-value, per target and group
data/processed/ivnc_validation_quintiles.csv  median of each target by IVNC
                                              quintile (is the relation monotone?)
data/processed/fig_ivnc_validation_communes.png

Run after ``src.index``: ``python -m src.validate_ivnc``.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from src import config

VALIDATION_OUT = config.PROCESSED / "ivnc_validation_communes.csv"
QUINTILES_OUT = config.PROCESSED / "ivnc_validation_quintiles.csv"
FIGURE_NAME = "ivnc_validation_communes"
N_BOOTSTRAP = 2_000

# target -> (expected sign of rho with the IVNC, independent of the IVNC inputs?)
TARGETS = {
    "comm_deprived_2024_pct": ("+", True),
    "poverty_2024_pct": ("+", False),
    "mpi_2024": ("+", False),
    "internet_use_est_pct": ("-", False),
}


def load() -> pd.DataFrame:
    """IVNC results joined to the validation targets, one row per commune."""
    results = pd.read_csv(config.IVNC_OUT, dtype={"code_commune": str})
    features = pd.read_csv(config.FEATURES_CSV, dtype={"code_commune": str})
    missing = [t for t in TARGETS if t not in features.columns]
    if missing:
        raise KeyError(f"communes_features.csv lacks {missing}: run `make features` first")
    table = results[["code_commune", "ivnc", "ivnc_class", "robust_top20", "is_rural"]].merge(
        features[["code_commune", "name_fr", "province", *TARGETS]],
        on="code_commune", how="left", validate="one_to_one",
    )
    if len(table) != config.N_COMMUNES:
        raise ValueError(f"expected {config.N_COMMUNES} communes, got {len(table)}")
    return table


def spearman_ci(x, y, n_boot: int = N_BOOTSTRAP, seed: int = config.INDEX_SEED):
    """Spearman rho, its p-value and a percentile bootstrap 95% interval."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    rho, p = spearmanr(x, y)
    rng = np.random.default_rng(seed)
    draws = np.empty(n_boot)
    for b in range(n_boot):
        index = rng.integers(0, len(x), len(x))
        draws[b] = spearmanr(x[index], y[index])[0]
    low, high = np.nanpercentile(draws, [2.5, 97.5])
    return float(rho), float(p), float(low), float(high), int(len(x))


def correlations(table: pd.DataFrame) -> pd.DataFrame:
    """One row per target and group (all / rural / urban)."""
    rural = table["is_rural"].astype(bool)
    groups = {"all": pd.Series(True, index=table.index), "rural": rural, "urban": ~rural}
    rows = []
    for target, (sign, independent) in TARGETS.items():
        for group, mask in groups.items():
            sub = table.loc[mask]
            rho, p, low, high, n = spearman_ci(sub["ivnc"], sub[target])
            rows.append({
                "target": target, "group": group, "n": n,
                "spearman": round(rho, 3), "ci_low": round(low, 3), "ci_high": round(high, 3),
                "p_value": p, "expected_sign": sign, "independent": independent,
                "agrees": bool(np.sign(rho) == (1 if sign == "+" else -1)),
            })
    return pd.DataFrame(rows)


def quintiles(table: pd.DataFrame) -> pd.DataFrame:
    """Median of each target in each IVNC quintile (1 = least vulnerable)."""
    frame = table.assign(ivnc_quintile=pd.qcut(table["ivnc"], 5, labels=[1, 2, 3, 4, 5]))
    out = (frame.groupby("ivnc_quintile", observed=True)
           .agg(n_communes=("ivnc", "size"), ivnc_median=("ivnc", "median"),
                **{f"{t}_median": (t, "median") for t in TARGETS})
           .reset_index())
    out["ivnc_quintile"] = out["ivnc_quintile"].astype(int)
    return out.round(3)


def figure(table: pd.DataFrame, result: pd.DataFrame):
    import matplotlib.pyplot as plt

    fig, panels = plt.subplots(1, 2, figsize=(11, 4.5))
    rural = table["is_rural"].astype(bool)
    for ax, target, label in zip(
        panels,
        ("comm_deprived_2024_pct", "poverty_2024_pct"),
        ("Privation en moyens de communication 2024 (%)",
         "Taux de pauvreté multidimensionnelle 2024 (%)"),
    ):
        for mask, name, color in ((~rural, "urbain", "#0E6E64"), (rural, "rural", "#C25A2C")):
            ax.scatter(table.loc[mask, "ivnc"], table.loc[mask, target],
                       s=18, alpha=0.75, color=color, label=name)
        row = result[(result["target"] == target) & (result["group"] == "all")].iloc[0]
        tag = "indépendant" if row["independent"] else "dimensions partagées"
        ax.set_title(f"ρ = {row['spearman']:.2f} [{row['ci_low']:.2f} ; {row['ci_high']:.2f}]"
                     f" · {tag}", fontsize=10)
        ax.set_xlabel("IVNC (0-100)")
        ax.set_ylabel(label)
        ax.grid(alpha=0.25)
    panels[0].legend(frameon=False, fontsize=8)
    fig.suptitle("Validation communale de l'IVNC (146 communes, données HCP)", fontsize=12)
    fig.text(0.01, 0.01, "Source : HCP, cartographie de la pauvreté multidimensionnelle 2024"
             " — calculs FractureNum", fontsize=7, color="#555555")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    return fig


def main() -> None:
    import matplotlib.pyplot as plt

    from src import maps

    table = load()
    result = correlations(table)
    quint = quintiles(table)
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    result.to_csv(VALIDATION_OUT, index=False)
    quint.to_csv(QUINTILES_OUT, index=False)
    fig = figure(table, result)
    path = maps.save(fig, FIGURE_NAME)
    plt.close(fig)

    shown = result[result["group"] == "all"]
    print(shown[["target", "n", "spearman", "ci_low", "ci_high", "independent", "agrees"]]
          .to_string(index=False))
    print(quint[["ivnc_quintile", "ivnc_median", "comm_deprived_2024_pct_median",
                 "poverty_2024_pct_median"]].to_string(index=False))
    print(f"wrote {VALIDATION_OUT}\nwrote {QUINTILES_OUT}\nwrote {path}")


if __name__ == "__main__":
    main()
