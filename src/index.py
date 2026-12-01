
"""Construction de l'Indice de Vulnérabilité Numérique Communale (IVNC)."""

import numpy as np
import pandas as pd

from src import config
from src.utils import save_processed


# ---------------------------------------------------------------------
# 1. Chargement des données
# ---------------------------------------------------------------------

def load():
    """Charge les données communales et le dictionnaire des indicateurs."""

    features_path = config.PROCESSED / "communes_features.csv"

    df = pd.read_csv(features_path)
    dictionary = pd.read_csv(config.DICTIONARY)

    if len(df) != config.N_COMMUNES:
        raise ValueError(
            f"Nombre de communes incorrect : {len(df)} "
            f"au lieu de {config.N_COMMUNES}"
        )

    if df["code_commune"].duplicated().any():
        raise ValueError("Des codes communes sont dupliqués.")

    return df, dictionary


# ---------------------------------------------------------------------
# 2. Préparation et normalisation des indicateurs
# ---------------------------------------------------------------------

def normalise_indicator(df, dictionary, column, transform=None):
    """
    Prépare un indicateur :
    - transformation éventuelle log1p ;
    - orientation pour que les valeurs élevées représentent
      une vulnérabilité élevée ;
    - winsorisation P1-P99 ;
    - normalisation min-max entre 0 et 1.
    """

    values = pd.to_numeric(df[column], errors="coerce").copy()

    # Les deux indicateurs mobiles manquants sont imputés
    # par la moyenne des autres communes.
    if column in ["mobile_dl_mbps_wmed", "mobile_lat_ms_wmed"]:
        values = values.fillna(values.mean())

    # Les indicateurs ruraux ne concernent pas les communes urbaines.
    if column in config.INDEX_RURAL_ONLY:
        values.loc[~df["is_rural"].astype(bool)] = np.nan

    # Transformation logarithmique éventuelle.
    if transform == "log1p":
        if (values.dropna() < 0).any():
            raise ValueError(
                f"Valeurs négatives incompatibles avec log1p : {column}"
            )
        values = np.log1p(values)

    # Orientation : direction "-" signifie qu'une valeur élevée
    # indique une situation moins vulnérable.
    direction_rows = dictionary.loc[
        dictionary["column"] == column, "direction"
    ]

    if direction_rows.empty:
        raise ValueError(f"Direction absente du dictionnaire : {column}")

    direction = str(direction_rows.iloc[0]).strip()

    if direction == "-":
        values = values.max() - values

    elif direction != "+":
        raise ValueError(
            f"Direction inconnue pour {column} : {direction}"
        )

    # Winsorisation P1-P99 sur les valeurs disponibles.
    valid = values.dropna()

    if valid.empty:
        raise ValueError(f"Aucune valeur disponible pour {column}")

    lower = valid.quantile(0.01)
    upper = valid.quantile(0.99)

    values = values.clip(lower=lower, upper=upper)

    # Normalisation min-max entre 0 et 1.
    minimum = values.min()
    maximum = values.max()

    if maximum == minimum:
        normalized = values * 0
    else:
        normalized = (values - minimum) / (maximum - minimum)

    # Absence de tests fixes = vulnérabilité maximale.
    if column == "fixed_dl_mbps_wmed":
        normalized = normalized.fillna(1.0)

    return normalized


def normalise_all(df, dictionary):
    """Normalise les 21 indicateurs."""

    indicators = {}

    for axis, specifications in config.INDEX_INDICATORS.items():
        for spec in specifications:
            column = spec["column"]
            transform = spec.get("transform")

            indicators[column] = normalise_indicator(
                df,
                dictionary,
                column,
                transform
            )

    return pd.DataFrame(indicators, index=df.index)


# ---------------------------------------------------------------------
# 3. Pondération des indicateurs
# ---------------------------------------------------------------------

def indicator_weights(df, column):
    """
    Poids normal : 1.
    Poids des observations signalées low_sample : 0.5.
    """

    weights = pd.Series(1.0, index=df.index)

    flag_column = config.INDEX_LOW_SAMPLE_FLAGS.get(column)

    if flag_column and flag_column in df.columns:
        flags = df[flag_column]

        if pd.api.types.is_bool_dtype(flags):
            low_sample = flags.fillna(False)

        elif pd.api.types.is_numeric_dtype(flags):
            low_sample = flags.fillna(0).eq(1)

        else:
            low_sample = (
                flags.astype(str).str.lower().str.strip()
                .isin(["true", "1", "yes", "low_sample"])
            )

        weights.loc[low_sample] = 0.5

    return weights


# ---------------------------------------------------------------------
# 4. Calcul des scores des quatre axes
# ---------------------------------------------------------------------

def axis_scores(df, normalized):
    """Calcule les scores A, B, C et D."""

    results = pd.DataFrame(index=df.index)

    for axis, specifications in config.INDEX_INDICATORS.items():

        columns = [spec["column"] for spec in specifications]

        values = normalized[columns].copy()

        weighted_values = pd.DataFrame(
            index=df.index,
            columns=columns,
            dtype=float
        )

        weighted_weights = pd.DataFrame(
            index=df.index,
            columns=columns,
            dtype=float
        )

        for column in columns:
            weights = indicator_weights(df, column)

            weighted_values[column] = values[column] * weights
            weighted_weights[column] = weights.where(
                values[column].notna(), 0.0
            )

        numerator = weighted_values.sum(axis=1, min_count=1)
        denominator = weighted_weights.sum(axis=1)

        score = numerator / denominator.replace(0, np.nan)

        results[f"axis_{axis}"] = score
        results[f"n_indicators_{axis}"] = df[columns].notna().sum(axis=1)

    return results


# ---------------------------------------------------------------------
# 5. Calcul de l'IVNC global
# ---------------------------------------------------------------------

def aggregate(axes):
    """
    Les quatre axes ont le même poids :
    25 % chacun.
    Résultat final entre 0 et 100.
    """

    axis_columns = ["axis_A", "axis_B", "axis_C", "axis_D"]

    ivnc = axes[axis_columns].mean(axis=1) * 100

    return ivnc.clip(0, 100)


# ---------------------------------------------------------------------
# 6. Classification et profil de vulnérabilité
# ---------------------------------------------------------------------

def classify(ivnc):
    """Classe les communes en cinq groupes de vulnérabilité."""

    ranks = ivnc.rank(method="first", ascending=True)

    classes = pd.qcut(
        ranks,
        q=5,
        labels=[1, 2, 3, 4, 5]
    )

    # Rang 1 = commune la plus vulnérable.
    rank = ivnc.rank(
        method="min",
        ascending=False
    ).astype(int)

    return classes.astype(int), rank


def profile(axes):
    """
    Identifie le principal profil de vulnérabilité
    à partir des scores standardisés (Z-score).

    Le profil représente la dimension la plus élevée
    relativement à la moyenne régionale.
    """

    profiles = pd.DataFrame(index=axes.index)

    profiles["Infrastructure"] = axes["axis_A"]
    profiles["Human"] = axes[["axis_B", "axis_C"]].mean(axis=1)
    profiles["Enclavement"] = axes["axis_D"]

    profiles = (profiles - profiles.mean()) / profiles.std(ddof=0)

    return profiles.idxmax(axis=1)
# ---------------------------------------------------------------------
# 7. Simulations Monte-Carlo : robustesse de l'IVNC
# ---------------------------------------------------------------------

def monte_carlo(df, normalized):
    """
    Réalise 10 000 simulations en faisant varier :
    - les poids des quatre axes ;
    - la fiabilité des indicateurs low_sample ;
    - l'indicateur retiré à chaque simulation ;
    - le traitement des données fixes manquantes ;
    - le traitement des indicateurs exclusivement ruraux.
    """

    rng = np.random.default_rng(config.INDEX_SEED)

    n = len(df)
    draws = config.MC_DRAWS

    axis_names = ["A", "B", "C", "D"]
    axis_columns = {
        axis: [s["column"] for s in config.INDEX_INDICATORS[axis]]
        for axis in axis_names
    }

    all_columns = [
        column
        for columns in axis_columns.values()
        for column in columns
    ]

    simulated_ivnc = np.empty((draws, n))

    print(f"\nLancement de {draws:,} simulations Monte-Carlo...")

    for iteration in range(draws):

        # Pondérations aléatoires des quatre axes.
        axis_weights = rng.dirichlet(np.ones(4))

        # Un indicateur est retiré aléatoirement.
        dropped = rng.choice(all_columns)

        axis_results = []

        for axis in axis_names:

            columns = axis_columns[axis]

            values = normalized[columns].copy()

            numerator = np.zeros(n)
            denominator = np.zeros(n)

            for column in columns:

                # Retrait aléatoire d'un indicateur.
                if column == dropped:
                    continue

                indicator_values = values[column].to_numpy(
                    dtype=float
                ).copy()

                valid = np.isfinite(indicator_values)

                # Traitement alternatif des mesures fixes absentes.
                if column == "fixed_dl_mbps_wmed":
                    missing_fixed = df[column].isna().to_numpy()

                    if rng.random() < 0.5:
                        valid[missing_fixed] = False
                    else:
                        indicator_values[missing_fixed] = 1.0
                        valid[missing_fixed] = True

                # Variante pour les indicateurs exclusivement ruraux :
                # les communes urbaines restent manquantes ou reçoivent
                # la valeur 0 (meilleure situation) dans cette variante.
                if column in config.INDEX_RURAL_ONLY:
                    urban = ~df["is_rural"].astype(bool).to_numpy()

                    if rng.random() < 0.5:
                        valid[urban] = False
                    else:
                        indicator_values[urban] = 0.0
                        valid[urban] = True

                # Fiabilité variable des indicateurs low_sample.
                factor = 1.0
                flag_column = config.INDEX_LOW_SAMPLE_FLAGS.get(column)

                if flag_column and flag_column in df.columns:

                    flags = df[flag_column]

                    if pd.api.types.is_bool_dtype(flags):
                        low_sample = flags.fillna(False).to_numpy()

                    elif pd.api.types.is_numeric_dtype(flags):
                        low_sample = flags.fillna(0).eq(1).to_numpy()

                    else:
                        low_sample = (
                            flags.astype(str).str.lower().str.strip()
                            .isin(["true", "1", "yes", "low_sample"])
                            .to_numpy()
                        )

                    factors = rng.uniform(0.5, 1.0, size=n)
                    weights = np.where(low_sample, factors, 1.0)

                else:
                    weights = np.ones(n)

                weights = weights * valid

                numerator += np.nan_to_num(
                    indicator_values, nan=0.0
                ) * weights

                denominator += weights

            axis_score = np.divide(
                numerator,
                denominator,
                out=np.full(n, np.nan),
                where=denominator > 0
            )

            axis_results.append(axis_score)

        axis_matrix = np.column_stack(axis_results)

        # Agrégation selon les poids aléatoires des axes.
        weighted_sum = np.nansum(
            axis_matrix * axis_weights,
            axis=1
        )

        available_weights = np.sum(
            np.isfinite(axis_matrix) * axis_weights,
            axis=1
        )

        simulated_ivnc[iteration] = np.divide(
            weighted_sum,
            available_weights,
            out=np.full(n, np.nan),
            where=available_weights > 0
        ) * 100

    # Classement de chaque commune dans chaque simulation.
    ranks = np.empty_like(simulated_ivnc)

    for i in range(draws):
        ranks[i] = pd.Series(
            simulated_ivnc[i]
        ).rank(
            method="average",
            ascending=False
        ).to_numpy()

    # Probabilité d'appartenir aux 20 % les plus vulnérables.
    top20_limit = int(np.ceil(n * 0.20))

    top20_frequency = (
        ranks <= top20_limit
    ).mean(axis=0)

    results = pd.DataFrame({
        "rank_median": np.nanmedian(ranks, axis=0),
        "rank_p05": np.nanpercentile(ranks, 5, axis=0),
        "rank_p95": np.nanpercentile(ranks, 95, axis=0),
        "top20_probability": top20_frequency,
        "robust_top20": top20_frequency >= 0.80
    })

    print("Simulations terminées.")

    return results


# ---------------------------------------------------------------------
# 8. Pipeline principal
# ---------------------------------------------------------------------

def main():

    print("\n=== CONSTRUCTION DE L'IVNC ===")

    # Chargement
    df, dictionary = load()
    print(f"Communes chargées : {len(df)}")

    # Normalisation
    normalized = normalise_all(df, dictionary)
    print("21 indicateurs normalisés.")

    # Calcul des axes
    axes = axis_scores(df, normalized)
    print("Scores des quatre axes calculés.")

    # Calcul de l'indice
    ivnc = aggregate(axes)

    # Classification
    ivnc_class, rank = classify(ivnc)

    # Profil
    commune_profile = profile(axes)
    # Variante de l'indice fondée sur la PCA
    ivnc_pca, weights_pca = calculate_pca_index(axes)

    print("\nPoids PCA des axes :")
    print(weights_pca.round(3))

    from sklearn.decomposition import PCA
    from sklearn.preprocessing import StandardScaler

    axis_columns = ["axis_A", "axis_B", "axis_C", "axis_D"]

    standardized_axes = StandardScaler().fit_transform(
        axes[axis_columns]
    )

    pca_model = PCA(n_components=1)
    pca_model.fit(standardized_axes)

    explained_variance = pca_model.explained_variance_ratio_[0]

    print(
        "Variance expliquée par la première composante : "
        f"{explained_variance:.2%}"
    )

    # Simulations Monte-Carlo
    mc_results = monte_carlo(df, normalized)

    # Assemblage des résultats
    results = df[
        ["code_commune", "province", "pop_2024", "is_rural"]
    ].copy()

    results = pd.concat([results, axes], axis=1)

    results["ivnc"] = ivnc
    results["ivnc_pca"] = ivnc_pca
    results["ivnc_class"] = ivnc_class
    results["rank"] = rank
    results["profile"] = commune_profile
    results["ivnc_participative"] = np.nan
    results = pd.concat(
        [results.reset_index(drop=True),
         mc_results.reset_index(drop=True)],
        axis=1
    )

    results = results.sort_values("code_commune").reset_index(drop=True)

    # Enregistrement avec les contrôles du projet.
    output_path = save_processed(
        results,
        "ivnc_results",
        allowed_missing=("ivnc_participative",),
    )
    print("\n=== RÉSULTATS ===")
    # Validation indépendante avec les données HCP.
    validation = validate(results)
    print(f"Fichier créé : {output_path}")
    print(f"Nombre de communes : {len(results)}")
    print(f"IVNC moyen : {results['ivnc'].mean():.2f}")
    print(f"IVNC minimum : {results['ivnc'].min():.2f}")
    print(f"IVNC maximum : {results['ivnc'].max():.2f}")

    print("\nRépartition des classes :")
    print(results["ivnc_class"].value_counts().sort_index())

    print("\nRépartition des profils :")
    print(results["profile"].value_counts())

    print("\nTop 5 des communes les plus vulnérables :")
    print(
        results.sort_values("ivnc", ascending=False)[
            ["code_commune", "province", "ivnc", "ivnc_class", "profile"]
        ].head(5).to_string(index=False)
    )
    print("\nRobustesse Monte-Carlo :")
    print(
        "Communes robustement dans le top 20 % :",
        int(results["robust_top20"].sum())
    )

    print("\nCommunes les plus robustes :")
    print(
        results.nlargest(10, "top20_probability")[
            ["code_commune", "province", "ivnc",
             "rank_median", "rank_p05", "rank_p95",
             "top20_probability"]
        ].to_string(index=False)
    )

    print("\n=== IVNC TERMINÉ ===")

# ---------------------------------------------------------------------
# 9. Variante PCA
# ---------------------------------------------------------------------

def pca_weights(axes):
    """
    Détermine les poids des quatre axes à partir des carrés
    des contributions de la première composante principale.
    """

    from sklearn.decomposition import PCA
    from sklearn.preprocessing import StandardScaler

    axis_columns = ["axis_A", "axis_B", "axis_C", "axis_D"]

    values = axes[axis_columns].astype(float)

    scaler = StandardScaler()
    standardized = scaler.fit_transform(values)

    pca = PCA(n_components=1, random_state=config.INDEX_SEED)
    pca.fit(standardized)

    loadings = pca.components_[0]
    squared_loadings = loadings ** 2

    weights = squared_loadings / squared_loadings.sum()

    return pd.Series(weights, index=axis_columns)


def calculate_pca_index(axes):
    """Calcule une variante de l'IVNC avec les poids PCA."""

    weights = pca_weights(axes)

    axis_columns = ["axis_A", "axis_B", "axis_C", "axis_D"]

    ivnc_pca = (
        axes[axis_columns]
        .mul(weights, axis=1)
        .sum(axis=1)
        * 100
    )

    return ivnc_pca, weights


# ---------------------------------------------------------------------
# 10. Validation externe avec les données HCP
# ---------------------------------------------------------------------

def validate(results):
    """
    Compare l'IVNC provincial pondéré par population
    aux taux provinciaux d'utilisation d'Internet du HCP.
    """

    from scipy.stats import spearmanr, pearsonr, linregress

    hcp_path = config.INTERNET_RATES
    hcp = pd.read_csv(hcp_path)

    hcp = hcp.loc[
        hcp["dimension"].eq("province"),
        ["category", "rate_pct"]
    ].copy()

    hcp = hcp.rename(columns={
        "category": "province",
        "rate_pct": "hcp_internet_rate_pct"
    })

    # Agrégation de l'IVNC par province :
    # moyenne pondérée par la population communale.
    provincial = (
        results.groupby("province")
        .apply(
            lambda group: pd.Series({
                "n_communes": len(group),
                "population": group["pop_2024"].sum(),
                "ivnc_weighted": np.average(
                    group["ivnc"],
                    weights=group["pop_2024"]
                )
            }),
            include_groups=False
        )
        .reset_index()
    )

    validation = provincial.merge(
        hcp,
        on="province",
        how="inner",
        validate="one_to_one"
    )

    if len(validation) != 8:
        raise ValueError(
            f"Validation incomplète : {len(validation)} provinces "
            "au lieu de 8."
        )

    # Corrélation : on s'attend à une relation négative.
    rho, p_value = spearmanr(
        validation["ivnc_weighted"],
        validation["hcp_internet_rate_pct"]
    )

    pearson_r, pearson_p = pearsonr(
        validation["ivnc_weighted"],
        validation["hcp_internet_rate_pct"]
    )

    # Résidus par rapport à la relation linéaire observée.
    regression = linregress(
        validation["ivnc_weighted"],
        validation["hcp_internet_rate_pct"]
    )

    validation["hcp_predicted_pct"] = (
        regression.intercept
        + regression.slope * validation["ivnc_weighted"]
    )

    validation["residual_pct"] = (
        validation["hcp_internet_rate_pct"]
        - validation["hcp_predicted_pct"]
    )

    validation["spearman_rho"] = rho
    validation["spearman_p_value"] = p_value
    validation["pearson_r"] = pearson_r
    validation["pearson_p_value"] = pearson_p

    output_path = config.PROCESSED / "ivnc_validation.csv"
    validation.to_csv(output_path, index=False)

    print("\n=== VALIDATION HCP ===")
    print(f"Provinces comparées : {len(validation)}")
    print(f"Spearman rho : {rho:.3f}")
    print(f"Spearman p-value : {p_value:.4f}")
    print(f"Pearson r : {pearson_r:.3f}")
    print(f"Pearson p-value : {pearson_p:.4f}")
    print(f"Fichier créé : {output_path}")

    print("\nComparaison provinciale :")
    print(
        validation[
            [
                "province",
                "ivnc_weighted",
                "hcp_internet_rate_pct",
                "residual_pct"
            ]
        ].round(2).to_string(index=False)
    )

    return validation


# ---------------------------------------------------------------------
# 8. Détail par indicateur (pour le site : « Pourquoi ce score ? »)
# ---------------------------------------------------------------------

def indicator_scores(df, normalized):
    """
    Une ligne par commune et par indicateur : le score 0-1 utilisé dans
    l'axe et son poids (1, 0,5 si faible échantillon, 0 si la valeur
    manque). La moyenne pondérée des scores d'un axe redonne exactement
    axis_scores().
    """

    rows = []

    for axis, specifications in config.INDEX_INDICATORS.items():
        for spec in specifications:
            column = spec["column"]
            score = normalized[column]
            weight = indicator_weights(df, column).where(score.notna(), 0.0)

            rows.append(pd.DataFrame({
                "code_commune": df["code_commune"].astype(str).values,
                "axis": axis,
                "indicator": column,
                "value": pd.to_numeric(df[column], errors="coerce").values,
                "score": score.values,
                "weight": weight.values,
            }))

    return pd.concat(rows, ignore_index=True)


def write_indicator_scores():
    """Écrit ivnc_indicators.csv sans relancer le Monte-Carlo ni réécrire ivnc_results.csv."""

    df, dictionary = load()
    normalized = normalise_all(df, dictionary)
    table = indicator_scores(df, normalized)
    config.IVNC_INDICATORS_OUT.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(config.IVNC_INDICATORS_OUT, index=False)
    print(f"Fichier créé : {config.IVNC_INDICATORS_OUT} ({len(table)} lignes)")
    return table


if __name__ == "__main__":
    import sys

    if "--indicators-only" in sys.argv:
        write_indicator_scores()
    else:
        main()
        write_indicator_scores()
