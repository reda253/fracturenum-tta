"""Commune typology: group the 146 communes by *kind* of digital vulnerability.

Run with ``python -m src.clustering``. The IVNC answers "how vulnerable?";
the typology answers "vulnerable how?", so that two communes with the same
score can receive different policies (a 4G mast versus digital mediation).

Inputs
    data/processed/ivnc_results.csv        axis_A..axis_D (when src.index is merged)
    data/processed/communes_features.csv   fallback: temporary axis scores
    data/processed/communes_features.gpkg  geometry, for the type map

Outputs
    data/processed/typology.csv            one row per commune
    data/processed/typology_profiles.csv   one row per type, with its policy
    data/processed/fig_typology_*.png      four figures for the report

Method (docs/plan_typology.md): standardise the four axes, scan k = 3..7,
Ward then K-means from the Ward centroids, renumber the types by mean IVNC,
bootstrap 500 times for stability, and name the types from their profile.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import dendrogram, linkage
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.metrics import (
    adjusted_rand_score,
    calinski_harabasz_score,
    silhouette_score,
)
from sklearn.preprocessing import StandardScaler

from src import config, maps
from src.utils import save_processed, temporary_axes

AXES = ["axis_A", "axis_B", "axis_C", "axis_D"]

# policy attached to each type name (spec §13)
POLICIES = {
    "Urbain connecté": "Maintenir l'infrastructure, développer les e-services avancés",
    "Rural moyennement équipé": "Renforcer la couverture et l'accompagnement de proximité",
    "Rural sous-équipé": "Extension 4G, service universel, couverture du territoire",
    "Rural sous-équipé, compétences fragiles":
        "Médiation numérique et formation, en plus de la couverture",
    "Enclavé et sous-équipé": "Unités mobiles et centres de proximité",
    "Périurbain en transition": "Anticiper la demande, monter en charge progressive",
}

# used to disambiguate two types that would get the same name


# --- inputs -----------------------------------------------------------------
def load_axes() -> tuple[pd.DataFrame, pd.Series, str]:
    """Axis scores per commune, plus the IVNC (used only to order the types).

    Reads ``ivnc_results.csv`` when the index has been merged; otherwise builds
    the temporary axes from the raw features. Both paths return the same
    columns, so nothing else in the module changes.
    """
    if config.IVNC_OUT.exists():
        results = pd.read_csv(config.IVNC_OUT, dtype={"code_commune": str})
        missing = [c for c in AXES if c not in results.columns]
        if missing:
            raise KeyError(f"{config.IVNC_OUT.name} lacks {missing}")
        axes = results[["code_commune"] + AXES].reset_index(drop=True)
        ivnc = results.set_index("code_commune")["ivnc"].astype("float64")
        return axes, ivnc, config.IVNC_OUT.name

    features = pd.read_csv(config.FEATURES_CSV, dtype={"code_commune": str})
    dictionary = pd.read_csv(config.DICTIONARY, dtype=str)
    scores = temporary_axes(features, dictionary)
    axes = pd.DataFrame({"code_commune": features["code_commune"].to_numpy()})
    axes[AXES] = scores[AXES].to_numpy()

    ivnc = pd.Series(
        axes[AXES].mean(axis=1).to_numpy() * 100,
        index=axes["code_commune"],
        name="ivnc",
    )
    return axes, ivnc, "temporary axes"


def standardise(axes: pd.DataFrame) -> np.ndarray:
    """StandardScaler on the four axes: no axis dominates the distances."""
    return StandardScaler().fit_transform(axes[AXES].to_numpy(dtype="float64"))


# --- clustering -------------------------------------------------------------
def scan_k(X: np.ndarray, ks=range(3, 8)) -> pd.DataFrame:
    """Silhouette, Calinski-Harabasz and Ward inertia for each k."""
    rows = []
    for k in ks:
        ward = AgglomerativeClustering(n_clusters=k, linkage="ward").fit(X)
        inertia = float(sum(
            ((X[ward.labels_ == label] - X[ward.labels_ == label].mean(axis=0)) ** 2).sum()
            for label in range(k)
        ))
        rows.append({
            "k": k,
            "silhouette": round(float(silhouette_score(X, ward.labels_)), 4),
            "calinski_harabasz": round(float(calinski_harabasz_score(X, ward.labels_)), 1),
            "ward_inertia": round(inertia, 3),
        })
    return pd.DataFrame(rows)


def _fit_model(X: np.ndarray, k: int, seed: int, n_init: int = 1) -> KMeans:
    """Ward gives the centroids, K-means refines them."""
    ward = AgglomerativeClustering(n_clusters=k, linkage="ward").fit(X)
    centroids = np.vstack([
        X[ward.labels_ == label].mean(axis=0) for label in range(k)
    ])
    return KMeans(
        n_clusters=k, init=centroids, n_init=n_init, random_state=seed
    ).fit(X)


def fit(X: np.ndarray, k: int, seed: int = config.CLUSTER_SEED) -> np.ndarray:
    """Final labels: the better of Ward-initialised and 50 random starts."""
    model = _fit_model(X, k, seed)
    alternative = KMeans(n_clusters=k, n_init=50, random_state=seed).fit(X)
    if alternative.inertia_ < model.inertia_:
        model = alternative
    return model.labels_


def order_types(labels: np.ndarray, ivnc) -> np.ndarray:
    """Renumber 1..k by mean IVNC, so type 1 is always the least vulnerable."""
    frame = pd.DataFrame({"label": labels, "ivnc": np.asarray(ivnc, dtype="float64")})
    means = frame.groupby("label")["ivnc"].mean().sort_values()
    mapping = {old: new for new, old in enumerate(means.index, start=1)}
    return np.array([mapping[label] for label in labels])


def _match_labels(predicted: np.ndarray, reference: np.ndarray, k: int) -> np.ndarray:
    """Map predicted labels onto the reference numbering (Hungarian algorithm)."""
    matrix = np.zeros((k, k), dtype=int)
    for pred, ref in zip(predicted, reference):
        matrix[int(pred), int(ref) - 1] += 1
    rows, cols = linear_sum_assignment(-matrix)
    mapping = {row: col + 1 for row, col in zip(rows, cols)}
    return np.array([mapping[int(label)] for label in predicted])


def bootstrap(X: np.ndarray, labels: np.ndarray, k: int,
              n: int = config.CLUSTER_BOOTSTRAP,
              seed: int = config.CLUSTER_SEED) -> tuple[np.ndarray, np.ndarray]:
    """ARI per run and per-commune stability under resampling."""
    rng = np.random.default_rng(seed)
    stability = np.zeros(len(X))
    aris = np.zeros(n)
    for run in range(n):
        index = rng.integers(0, len(X), len(X))
        model = _fit_model(X[index], k, seed + run)
        predicted = model.predict(X)
        mapped = _match_labels(predicted, labels, k)
        aris[run] = adjusted_rand_score(labels, mapped)
        stability += (mapped == labels)
    return aris, stability / n


# --- descriptions -----------------------------------------------------------
def name_types(profiles: pd.DataFrame) -> list[str]:
    """Name the types from their order and profile.

    On our data the typology is an intensity gradient rather than five
    distinct kinds: the extreme groups are clear (metropolitan, enclaved),
    the middle ones differ by equipment versus skills. The names say exactly
    that, and the four groups still carry distinct policies.
    """
    order = profiles.sort_values("mean_ivnc").index.tolist()
    middle = order[1:-1]
    # skills versus equipment is judged *relatively*: axis A sits above axis B
    # in every type, so an absolute ``b >= a`` cannot separate the middle
    # groups. The middle type with the largest B - A gap is the skills one.
    gap = {i: float(profiles.loc[i, "axis_B"] - profiles.loc[i, "axis_A"]) for i in middle}
    skills = max(gap, key=gap.get) if len(middle) > 1 else None
    names: dict = {}
    for position, index in enumerate(order):
        row = profiles.loc[index]
        a, b, _, d = (float(row[f"axis_{axis}"]) for axis in "ABCD")
        if position == 0:
            name = "Urbain connecté"
        elif position == len(order) - 1:
            name = "Enclavé et sous-équipé" if d >= 0.45 else "Rural sous-équipé"
        elif index == skills or (skills is None and b >= a):
            name = "Rural sous-équipé, compétences fragiles"
        else:
            name = "Rural moyennement équipé"
        names[index] = name
    return [names[index] for index in profiles.index]


def _disambiguate(labels: list[str]) -> list[str]:
    """Safety net: two types must never share a name."""
    seen: set[str] = set()
    out = []
    for label in labels:
        suffix = 2
        unique = label
        while unique in seen:
            unique = f"{label} ({suffix})"
            suffix += 1
        seen.add(unique)
        out.append(unique)
    return out


def describe(labels: np.ndarray, ivnc: pd.Series, axes: pd.DataFrame,
             features: pd.DataFrame) -> pd.DataFrame:
    """One row per type: profile, size, population, provinces and policy."""
    frame = features[["code_commune", "province", "pop_2024"]].merge(
        axes, on="code_commune", validate="one_to_one"
    )
    # ``labels`` follow the row order of ``axes``, but the merge returns the
    # order of ``features``: attach them by commune code, never by position
    by_code = pd.Series(np.asarray(labels), index=axes["code_commune"].to_numpy())
    frame["type"] = frame["code_commune"].map(by_code).to_numpy()
    frame["ivnc"] = frame["code_commune"].map(ivnc)

    rows = []
    for type_id, group in frame.groupby("type"):
        profile = {f"axis_{axis}": float(group[f"axis_{axis}"].mean()) for axis in "ABCD"}
        profile.update({
            "type": int(type_id),
            "n_communes": int(len(group)),
            "population": int(group["pop_2024"].sum()),
            "mean_ivnc": float(group["ivnc"].mean()),
            "province_main": group["province"].value_counts().index[0],
            "provinces": ", ".join(
                f"{name} ({count})"
                for name, count in group["province"].value_counts().items()
            ),
        })
        rows.append(profile)

    profiles = pd.DataFrame(rows).sort_values("type").reset_index(drop=True)
    profiles["type_label"] = _disambiguate(name_types(profiles))
    profiles["policy"] = profiles["type_label"].map(
        lambda label: POLICIES.get(label.split(" (")[0], "")
    )
    return profiles


# --- figures ----------------------------------------------------------------
def scan_figure(scan: pd.DataFrame, k: int):
    import matplotlib.pyplot as plt

    fig, panels = plt.subplots(1, 3, figsize=(12, 3.6))
    for ax, column, title in zip(
        panels,
        ("silhouette", "calinski_harabasz", "ward_inertia"),
        ("Silhouette", "Calinski-Harabasz", "Inertie de Ward"),
    ):
        ax.plot(scan["k"], scan[column], marker="o", color="#0E6E64")
        ax.axvline(k, color="#C25A2C", ls="--", lw=1)
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("k (nombre de types)")
        ax.grid(alpha=0.25)
    fig.tight_layout()
    return fig


def dendrogram_figure(X: np.ndarray, k: int):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 4.5))
    tree = linkage(X, method="ward")
    dendrogram(tree, no_labels=True, color_threshold=tree[-k + 1, 2], ax=ax)
    ax.set_title(f"Dendrogramme de Ward (k = {k})", fontsize=12)
    ax.set_ylabel("distance")
    ax.grid(axis="y", alpha=0.2)
    fig.tight_layout()
    return fig


def profiles_figure(profiles: pd.DataFrame):
    import matplotlib.pyplot as plt

    matrix = profiles[[f"axis_{axis}" for axis in "ABCD"]].to_numpy(dtype=float)
    fig, ax = plt.subplots(figsize=(7.5, 0.7 * len(profiles) + 2))
    image = ax.imshow(matrix, cmap="Oranges", vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(4), [f"Axe {axis}" for axis in "ABCD"])
    ax.set_yticks(range(len(profiles)), profiles["type_label"], fontsize=9)
    for row in range(matrix.shape[0]):
        for col in range(matrix.shape[1]):
            value = matrix[row, col]
            ax.text(col, row, f"{value:.2f}", ha="center", va="center",
                    fontsize=8, color="white" if value > 0.55 else "#333333")
    ax.set_title("Profil moyen des types (1 = plus vulnérable)", fontsize=12)
    fig.colorbar(image, ax=ax, shrink=0.7, label="score d'axe")
    fig.tight_layout()
    return fig


def map_figure(table: pd.DataFrame):
    """Categorical map of the types, through the shared map standard."""
    import geopandas as gpd

    communes = gpd.read_file(config.FEATURES_GPKG)[["code_commune", "geometry"]]
    communes["code_commune"] = communes["code_commune"].astype(str)
    merged = communes.merge(
        table[["code_commune", "type", "type_label"]], on="code_commune", how="left"
    )

    # colours follow the vulnerability gradient: light = least vulnerable
    ordered = table.sort_values("type")[["type", "type_label"]].drop_duplicates("type")
    palette = config.VULN_PALETTE
    indices = np.linspace(0, len(palette) - 1, len(ordered)).round().astype(int)
    colors = {
        row.type_label: palette[index]
        for index, (_, row) in zip(indices, ordered.iterrows())
    }

    ax = maps.categorical(
        merged, "type_label", colors=colors,
        title="Typologie des communes (IVNC 2024)",
    )
    return ax.figure


# --- main -------------------------------------------------------------------
def main() -> None:
    import matplotlib.pyplot as plt

    axes, ivnc, source = load_axes()
    features = pd.read_csv(config.FEATURES_CSV, dtype={"code_commune": str})
    X = standardise(axes)
    target = ivnc.reindex(axes["code_commune"]).to_numpy(dtype="float64")

    low, high = config.TYPOLOGY_K_RANGE
    scan = scan_k(X, range(low, high + 1))
    k = int(config.TYPOLOGY_K)

    labels = order_types(fit(X, k), target)
    aris, stability = bootstrap(X, labels, k)
    median_ari = float(np.median(aris))
    if median_ari < config.TRANSITIONAL_THRESHOLD and k > low:
        print(f"ARI median {median_ari:.3f} < {config.TRANSITIONAL_THRESHOLD}: trying k = {k - 1}")
        fewer_labels = order_types(fit(X, k - 1), target)
        fewer_aris, fewer_stability = bootstrap(X, fewer_labels, k - 1)
        fewer_median = float(np.median(fewer_aris))
        # only switch when the smaller k is actually more stable
        if fewer_median > median_ari:
            k, labels, aris, stability, median_ari = (
                k - 1, fewer_labels, fewer_aris, fewer_stability, fewer_median
            )
        else:
            print(f"k = {k - 1} is less stable (ARI {fewer_median:.3f}): keeping k = {k}")

    profiles = describe(labels, ivnc, axes, features)

    table = pd.DataFrame({"code_commune": axes["code_commune"], "type": labels})
    table = table.merge(profiles[["type", "type_label"]], on="type", how="left")
    table["transitional"] = stability < config.TRANSITIONAL_THRESHOLD
    table["type_stability"] = np.round(stability, 4)
    table = table[["code_commune", "type", "type_label", "transitional", "type_stability"]]
    table = table.sort_values("code_commune").reset_index(drop=True)

    csv = save_processed(table, "typology")
    profiles.round(4).to_csv(config.TYPOLOGY_PROFILES_OUT, index=False)

    figures = {
        "typology_k": scan_figure(scan, k),
        "typology_dendrogram": dendrogram_figure(X, k),
        "typology_profiles": profiles_figure(profiles),
        "typology_map": map_figure(table),
    }
    for name, fig in figures.items():
        maps.save(fig, name)
        plt.close(fig)

    print(f"source          {source}")
    print(f"k               {k}")
    print(f"ARI median      {median_ari:.3f}")
    print(f"transitional    {int(table['transitional'].sum())} communes")
    for _, row in profiles.iterrows():
        print(f"  type {int(row['type'])}  {row['type_label']:<32} "
              f"{int(row['n_communes']):>3} communes  {int(row['population']):>9,} hab")
    print(f"wrote {csv}")
    print(f"wrote {config.TYPOLOGY_PROFILES_OUT}")


if __name__ == "__main__":
    main()
