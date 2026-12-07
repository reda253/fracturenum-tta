"""Hotspots: are vulnerabilities geographically concentrated?

Run with ``python -m src.spatial``. The IVNC says *how* vulnerable a commune
is, the typology says *how* it is vulnerable, and this module says *where* the
vulnerable communes form clusters, so that a provincial programme (HH), a
targeted local action (HL) or a proximity centre (LH) can be decided.

Inputs
    data/processed/communes_features.gpkg  geometry, province, population
    data/processed/ivnc_results.csv        axis_A..D and ivnc when merged;
                                           temporary axes otherwise
    data/processed/typology.csv            optional, for the side-by-side map

Outputs
    data/processed/hotspots.csv            one row per commune
    data/processed/hotspots_global.csv     Moran's I and cluster counts
    data/processed/fig_lisa_*.png          five figures for the report

Method (docs/05_analyse_spatiale.md): Queen contiguity, row-standardised;
global Moran's I; local Moran (LISA) with Benjamini-Hochberg FDR; Getis-Ord
Gi* as a control; a KNN-6 robustness check; a bivariate LISA of the IVNC
against the estimated internet use.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from esda import G_Local, Moran, Moran_Local, Moran_Local_BV, fdr
from libpysal.weights import KNN, Queen, lag_spatial

from src import config, maps
from src.utils import temporary_axes

AXES = ["axis_A", "axis_B", "axis_C", "axis_D"]

# mapped in the outputs: the IVNC, the four axes, and two bonuses
VARIABLES = ["ivnc"] + AXES + ["internet_use_est_pct", "illiteracy_gender_gap_pts"]


# --- inputs -----------------------------------------------------------------
def load() -> tuple:
    """Commune polygons with the IVNC, the axes and the two context columns."""
    import geopandas as gpd

    gdf = gpd.read_file(config.FEATURES_GPKG)
    gdf["code_commune"] = gdf["code_commune"].astype(str)
    if gdf.crs is None:
        raise ValueError("communes_features.gpkg has no CRS")

    if config.IVNC_OUT.exists():
        results = pd.read_csv(config.IVNC_OUT, dtype={"code_commune": str})
        keep = results[["code_commune", "ivnc"] + AXES]
        gdf = gdf.drop(columns=[c for c in ["ivnc"] + AXES if c in gdf.columns])
        gdf = gdf.merge(keep, on="code_commune", how="left", validate="one_to_one")
        source = config.IVNC_OUT.name
    else:
        features = pd.read_csv(config.FEATURES_CSV, dtype={"code_commune": str})
        dictionary = pd.read_csv(config.DICTIONARY, dtype=str)
        scores = temporary_axes(features, dictionary).reset_index(drop=True)
        scores.insert(0, "code_commune", features["code_commune"].to_numpy())
        scores["ivnc"] = scores[AXES].mean(axis=1) * 100
        gdf = gdf.drop(columns=[c for c in AXES if c in gdf.columns])
        gdf = gdf.merge(scores, on="code_commune", how="left", validate="one_to_one")
        source = "temporary axes"

    missing = gdf[VARIABLES].isna().any()
    if missing.any():
        raise ValueError(f"missing values in {missing[missing].index.tolist()}")
    return gdf.reset_index(drop=True), source


# --- spatial statistics -----------------------------------------------------
def weights(gdf, kind: str = "queen"):
    """Spatial weights, row-standardised; Queen is the main choice."""
    if kind == "queen":
        w = Queen.from_dataframe(gdf, use_index=False)
    elif kind == "knn6":
        w = KNN.from_dataframe(gdf, k=6, use_index=False)
    else:
        raise ValueError(f"unknown weights kind: {kind!r}")
    w.transform = "r"
    if w.islands:
        raise ValueError(f"{kind} weights have islands: {w.islands}")
    return w


def global_moran(y, w, seed: int = config.SPATIAL_SEED) -> dict:
    """Moran's I with a permutation p-value (Moran has no seed argument)."""
    np.random.seed(seed)  # esda 2.6: Moran() does not accept seed=
    statistic = Moran(np.asarray(y, dtype="float64"), w,
                      permutations=config.SPATIAL_PERMUTATIONS)
    return {
        "moran_i": float(statistic.I),
        "moran_p": float(statistic.p_sim),
        "moran_z": float(statistic.z_sim),
    }


def _check_permutation_floor(threshold: float, n: int,
                             alpha: float = config.LISA_ALPHA) -> float:
    """Guard against an unreachable FDR threshold.

    With P permutations the smallest p-value esda can return is 1/(P+1). The
    Benjamini-Hochberg threshold cannot exceed alpha/n, so when
    alpha/n < 1/(P+1) no commune can ever be declared significant, whatever
    the signal. That is a design error, not a result: fail loudly.
    """
    floor = 1.0 / (config.SPATIAL_PERMUTATIONS + 1)
    if threshold < floor:
        needed = int(np.ceil(n / alpha))
        raise ValueError(
            f"FDR threshold {threshold:.5f} is below the permutation floor "
            f"{floor:.5f}: no commune can be significant. Raise "
            f"SPATIAL_PERMUTATIONS above {needed} (alpha={alpha}, n={n})."
        )
    return threshold


def local_moran(y, w, seed: int = config.SPATIAL_SEED,
                alpha: float = config.LISA_ALPHA) -> tuple[pd.DataFrame, float]:
    """LISA quadrants, permutation p-values and Benjamini-Hochberg FDR."""
    statistic = Moran_Local(
        np.asarray(y, dtype="float64"), w,
        permutations=config.SPATIAL_PERMUTATIONS, seed=seed,
    )
    threshold = _check_permutation_floor(
        float(fdr(statistic.p_sim, alpha)), len(statistic.p_sim), alpha
    )
    significant = statistic.p_sim <= threshold
    classes = np.select(
        [statistic.q == 1, statistic.q == 2, statistic.q == 3, statistic.q == 4],
        ["HH", "LH", "LL", "HL"],
        default="ns",
    )
    frame = pd.DataFrame({
        "quadrant": statistic.q,
        "p": statistic.p_sim,
        "fdr_significant": significant,
        "lisa_class": np.where(significant, classes, "ns"),
    })
    return frame, threshold


def getis_ord(y, w, seed: int = config.SPATIAL_SEED) -> pd.DataFrame:
    """Getis-Ord Gi* z-score and permutation p-value.

    Gi* includes the observation itself, so the weights are rebuilt as binary
    (the classical formulation) instead of reusing the row-standardised matrix,
    where esda would have to guess the diagonal.
    """
    from libpysal.weights import W

    binary = W(w.neighbors, silence_warnings=True)
    binary.transform = "b"
    statistic = G_Local(
        np.asarray(y, dtype="float64"), binary, star=True,
        permutations=config.SPATIAL_PERMUTATIONS, seed=seed,
    )
    return pd.DataFrame({"gi_z": statistic.z_sim, "gi_p": statistic.p_sim})


def bivariate(x, y, w, seed: int = config.SPATIAL_SEED,
              alpha: float = config.LISA_ALPHA) -> pd.Series:
    """Bivariate LISA classes: local association between x and the lag of y."""
    x = np.asarray(x, dtype="float64")
    y = np.asarray(y, dtype="float64")
    statistic = Moran_Local_BV(
        x, y, w, permutations=config.SPATIAL_PERMUTATIONS, seed=seed,
    )
    threshold = _check_permutation_floor(
        float(fdr(statistic.p_sim, alpha)), len(statistic.p_sim), alpha
    )
    significant = statistic.p_sim <= threshold
    quadrant = getattr(statistic, "q", None)
    if quadrant is None:  # older esda builds: derive the quadrant from the signs
        lag = np.asarray(lag_spatial(w, (y - y.mean()) / y.std()))
        z = (x - x.mean()) / x.std()
        quadrant = np.select(
            [(z > 0) & (lag > 0), (z <= 0) & (lag > 0),
             (z <= 0) & (lag <= 0), (z > 0) & (lag <= 0)],
            [1, 2, 3, 4],
        )
    classes = np.select(
        [quadrant == 1, quadrant == 2, quadrant == 3, quadrant == 4],
        ["HH", "LH", "LL", "HL"],
        default="ns",
    )
    return pd.Series(np.where(significant, classes, "ns"), name="lisa_class")


# --- figures ----------------------------------------------------------------
def lisa_map(gdf, title: str, ax=None):
    """One LISA map through the shared map standard."""
    return maps.categorical(gdf, "lisa_class", title=title, ax=ax)


def lisa_axes_figure(gdf, classes: dict):
    """2 x 2 small maps, one per axis."""
    fig, panels = plt.subplots(2, 2, figsize=(12, 10))
    for ax, axis in zip(panels.ravel(), "ABCD"):
        frame = gdf.copy()
        frame["lisa_class"] = classes[f"axis_{axis}"]
        lisa_map(frame, f"Axe {axis}", ax=ax)
    fig.tight_layout()
    return fig


def moran_scatter(y, w, title: str = "Diagramme de Moran (IVNC)"):
    """Standardised value against its spatial lag, with the four quadrants."""
    values = np.asarray(y, dtype="float64")
    standardised = (values - values.mean()) / values.std()
    lag = np.asarray(lag_spatial(w, standardised))

    fig, ax = plt.subplots(figsize=(6.5, 6))
    ax.scatter(standardised, lag, s=22, color="#0E6E64", alpha=0.8, edgecolor="white")
    ax.axvline(0, color="#666666", lw=0.8)
    ax.axhline(0, color="#666666", lw=0.8)
    slope = float(np.polyfit(standardised, lag, 1)[0])
    grid = np.linspace(standardised.min(), standardised.max(), 20)
    ax.plot(grid, slope * grid, color="#C25A2C", lw=1.6,
            label=f"pente = I = {slope:.3f}")
    corners = {
        "HH": (standardised.max() * 0.85, lag.max() * 0.9),
        "LH": (standardised.min() * 0.85, lag.max() * 0.9),
        "LL": (standardised.min() * 0.85, lag.min() * 0.9),
        "HL": (standardised.max() * 0.85, lag.min() * 0.9),
    }
    for label, (x, y) in corners.items():
        ax.text(x, y, label, fontsize=9, color="#666666", ha="center")
    ax.set_xlabel("IVNC standardisé")
    ax.set_ylabel("Décalage spatial (moyenne des voisins)")
    ax.set_title(title, fontsize=12)
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    ax.grid(alpha=0.2)
    fig.tight_layout()
    return fig


def side_by_side_figure(gdf, typology: pd.DataFrame):
    """The pitch slide: LISA clusters next to the commune types."""
    fig, panels = plt.subplots(1, 2, figsize=(15, 7))
    lisa_map(gdf, "Grappes LISA de l'IVNC", ax=panels[0])
    merged = gdf.merge(
        typology[["code_commune", "type_label"]], on="code_commune", how="left"
    )
    maps.categorical(merged, "type_label", title="Typologie des communes", ax=panels[1])
    fig.tight_layout()
    return fig


# --- main -------------------------------------------------------------------
def main() -> None:
    gdf, source = load()
    w = weights(gdf, "queen")
    w_knn = weights(gdf, "knn6")

    results = {}
    rows = []
    for variable in VARIABLES:
        local, threshold = local_moran(gdf[variable], w)
        gi = getis_ord(gdf[variable], w)
        local["gi_z"] = gi["gi_z"].to_numpy()
        local["gi_p"] = gi["gi_p"].to_numpy()
        results[variable] = local

        hh = local["lisa_class"].to_numpy() == "HH"
        confirmed = hh & (local["gi_z"].to_numpy() > 0) & (local["gi_p"].to_numpy() < 0.05)
        rows.append({
            "variable": variable,
            **global_moran(gdf[variable], w),
            "fdr_threshold": round(threshold, 4),
            "n_significant": int(local["fdr_significant"].sum()),
            "n_hh": int((local["lisa_class"] == "HH").sum()),
            "n_lh": int((local["lisa_class"] == "LH").sum()),
            "n_ll": int((local["lisa_class"] == "LL").sum()),
            "n_hl": int((local["lisa_class"] == "HL").sum()),
            "n_ns": int((local["lisa_class"] == "ns").sum()),
            "hh_confirmed_by_gi": int(confirmed.sum()),
        })

    # robustness: how the LISA classes of the IVNC move with KNN-6 neighbours
    knn_local, _ = local_moran(gdf["ivnc"], w_knn)
    queen = results["ivnc"]["lisa_class"].to_numpy()
    knn = knn_local["lisa_class"].to_numpy()
    robustness = {
        "knn6_changed": int((queen != knn).sum()),
        "knn6_lost": int(((queen != "ns") & (knn == "ns")).sum()),
        "knn6_gained": int(((queen == "ns") & (knn != "ns")).sum()),
        "knn6_switched": int(((queen != "ns") & (knn != "ns") & (queen != knn)).sum()),
    }
    for row in rows:
        for key, value in robustness.items():
            row[key] = value if row["variable"] == "ivnc" else np.nan

    global_table = pd.DataFrame(rows)
    global_table.to_csv(config.HOTSPOTS_GLOBAL_OUT, index=False)

    main_result = results["ivnc"]
    gdf["lisa_class"] = main_result["lisa_class"].to_numpy()
    hotspots = pd.DataFrame({
        "code_commune": gdf["code_commune"],
        "lisa_class": main_result["lisa_class"].to_numpy(),
        "lisa_p": np.round(main_result["p"].to_numpy(), 4),
        "lisa_p_fdr": main_result["fdr_significant"].to_numpy(),
        "gi_z": np.round(main_result["gi_z"].to_numpy(), 3),
    })
    for axis in "ABCD":
        hotspots[f"lisa_class_{axis}"] = results[f"axis_{axis}"]["lisa_class"].to_numpy()
    hotspots["lisa_class_bv"] = bivariate(
        gdf["ivnc"], gdf["internet_use_est_pct"], w
    ).to_numpy()
    hotspots = hotspots.sort_values("code_commune").reset_index(drop=True)
    hotspots.to_csv(config.HOTSPOTS_OUT, index=False)

    figures = {
        "lisa_map": lisa_map(gdf, "Grappes LISA de l'IVNC (FDR)").figure,
        "moran_scatter": moran_scatter(gdf["ivnc"], w),
        "lisa_axes": lisa_axes_figure(
            gdf, {variable: results[variable]["lisa_class"].to_numpy()
                  for variable in VARIABLES}
        ),
    }
    if config.TYPOLOGY_OUT.exists():
        typology = pd.read_csv(config.TYPOLOGY_OUT, dtype={"code_commune": str})
        figures["lisa_types_side_by_side"] = side_by_side_figure(gdf, typology)

    gender = gdf.copy()
    gender["lisa_class"] = results["illiteracy_gender_gap_pts"]["lisa_class"].to_numpy()
    figures["gender_gap_hotspots"] = lisa_map(
        gender, "Grappes LISA de l'écart de genre (alphabétisation)"
    ).figure

    for name, fig in figures.items():
        maps.save(fig, name)
        plt.close(fig)

    main_row = global_table.set_index("variable").loc["ivnc"]
    print(f"source          {source}")
    print(f"weights         Queen, row-standardised, {len(w.neighbors)} communes, no island")
    print(f"Moran I (IVNC)  {main_row['moran_i']:.3f}  (p = {main_row['moran_p']:.3f})")
    print(f"LISA IVNC       HH {int(main_row['n_hh'])}  LH {int(main_row['n_lh'])}  "
          f"LL {int(main_row['n_ll'])}  HL {int(main_row['n_hl'])}  "
          f"ns {int(main_row['n_ns'])}")
    print(f"FDR threshold   {main_row['fdr_threshold']:.4f}")
    print(f"Gi* agreement   {int(main_row['hh_confirmed_by_gi'])} of "
          f"{int(main_row['n_hh'])} HH confirmed (z > 0, p < 0.05)")
    print(f"KNN-6           {robustness['knn6_changed']} communes change class "
          f"({robustness['knn6_lost']} lost, {robustness['knn6_gained']} gained, "
          f"{robustness['knn6_switched']} switched)")
    print(f"wrote {config.HOTSPOTS_OUT}")
    print(f"wrote {config.HOTSPOTS_GLOBAL_OUT}")


if __name__ == "__main__":
    main()
