# Rapport technique — Indice de Vulnérabilité Numérique Communale (IVNC)

**Projet :** FractureNum TTA
**Territoire :** Région Tanger-Tétouan-Al Hoceïma (TTA), Maroc
**Périmètre :** 146 communes
**Version :** 1.0
**Année de référence :** 2024–2026

---

## Résumé exécutif

Ce rapport présente la conception, la construction et la validation de l'Indice de Vulnérabilité Numérique Communale (IVNC), développé dans le cadre du projet FractureNum TTA.

L'objectif de cet indice est de mesurer les disparités territoriales de vulnérabilité numérique entre les 146 communes de la région Tanger-Tétouan-Al Hoceïma. Il repose sur 21 indicateurs regroupés en quatre axes complémentaires : infrastructures numériques, capital humain, conditions socio-économiques et enclavement territorial.

L'IVNC est un indice composite compris entre 0 et 100. Une valeur élevée traduit une vulnérabilité numérique plus importante. Le calcul principal repose sur une pondération égale des quatre axes, tandis qu'une analyse de robustesse par simulations Monte Carlo et une variante fondée sur l'analyse en composantes principales (PCA) permettent d'examiner la stabilité des résultats.

Les résultats obtenus montrent une moyenne régionale de 54,97, avec des valeurs comprises entre 14,24 et 80,51. La validation provinciale, réalisée à partir des données du Haut-Commissariat au Plan (HCP), révèle une forte corrélation négative entre l'IVNC et le taux d'utilisation d'Internet (Spearman : -0,952 ; p = 0,00026).

Ces résultats constituent un outil d'aide à la décision pour identifier les territoires prioritaires et orienter les politiques publiques de réduction de la fracture numérique.

---

## 1. Introduction et contexte

La transformation numérique constitue un levier important de développement économique, social et territorial. Cependant, les bénéfices de cette transformation ne sont pas répartis uniformément entre les territoires.

Les disparités d'accès aux infrastructures, les différences de compétences numériques, les conditions socio-économiques et l'éloignement des services peuvent limiter la participation de certaines populations à la société numérique.

Dans la région Tanger-Tétouan-Al Hoceïma, ces disparités nécessitent une analyse territoriale à une échelle suffisamment fine pour identifier les communes les plus vulnérables.

Dans cette perspective, le projet FractureNum TTA propose la construction d'un indice composite permettant de synthétiser plusieurs dimensions de la vulnérabilité numérique au niveau communal.

L'IVNC vise ainsi à fournir une lecture multidimensionnelle de la fracture numérique, au-delà de la seule disponibilité des infrastructures de télécommunication.

## 2. Objectifs de l'indice

Les objectifs principaux de l'IVNC sont les suivants :

- Mesurer la vulnérabilité numérique des 146 communes de la région TTA.
- Identifier les principales dimensions contribuant à cette vulnérabilité.
- Comparer les situations communales à travers une échelle commune de 0 à 100.
- Classer les communes en cinq groupes de vulnérabilité.
- Identifier le profil dominant de vulnérabilité de chaque commune.
- Évaluer la stabilité des classements à travers des simulations.
- Examiner la cohérence externe de l'indice à partir des données provinciales du HCP.

L'IVNC est conçu comme un outil descriptif et territorial d'aide à la décision. Il ne constitue pas une mesure causale de la fracture numérique.

## 3. Périmètre géographique et données

### 3.1. Territoire étudié

L'étude porte sur les 146 communes de la région Tanger-Tétouan-Al Hoceïma.

L'unité statistique retenue est la commune. Cette échelle permet de mettre en évidence les disparités territoriales et de produire des résultats utilisables dans la planification locale.

### 3.2. Sources et organisation des données

La construction de l'indice s'appuie principalement sur les données communales harmonisées dans le fichier `communes_features.csv`, accompagnées du dictionnaire des indicateurs `dictionary.csv`.

Les données de référence relatives à l'utilisation d'Internet du HCP sont mobilisées séparément pour la validation provinciale.

Les données sont organisées selon les principes suivants :

- Harmonisation des identifiants communaux.
- Vérification de la disponibilité des indicateurs.
- Contrôle des valeurs manquantes.
- Vérification du sens d'interprétation des indicateurs.
- Conservation des valeurs manquantes lorsqu'elles correspondent à une absence réelle d'observation ou à une situation non applicable.

Les données brutes et les fichiers contenant des informations géographiques confidentielles ne sont pas reproduits dans ce rapport.

## 4. Structure conceptuelle de l'IVNC

L'indice est construit autour de quatre axes complémentaires comprenant au total 21 indicateurs.

### 4.1. Axe A — Infrastructures numériques

Cet axe mesure les conditions d'accès et la qualité des infrastructures numériques.

Il comprend cinq indicateurs :

1. `mobile_dl_mbps_wmed` : débit descendant mobile.
2. `mobile_lat_ms_wmed` : latence mobile.
3. `fixed_dl_mbps_wmed` : débit descendant fixe.
4. `mobile_tests_per_1000` : nombre de tests mobiles pour 1 000 habitants.
5. `internet_cafe_per_10k` : nombre de cybercafés pour 10 000 habitants.

L'objectif est de représenter les disparités de disponibilité, de performance et d'accès aux services numériques.

### 4.2. Axe B — Capital humain

Cet axe représente certaines caractéristiques éducatives et démographiques susceptibles d'influencer les capacités d'utilisation des outils numériques.

Il comprend quatre indicateurs :

1. `illiteracy_10p_f_pct` : taux d'analphabétisme féminin parmi les personnes de 10 ans et plus.
2. `primary_or_less_pct` : part de la population ayant un niveau primaire ou inférieur.
3. `reads_french_pct` : part de la population sachant lire le français.
4. `pop_60p_pct` : part de la population âgée de 60 ans et plus.

Ces indicateurs permettent d'intégrer les dimensions éducatives et démographiques de la vulnérabilité.

### 4.3. Axe C — Conditions socio-économiques et territoriales

Cet axe regroupe six indicateurs :

1. `unemployment_pct` : taux de chômage.
2. `activity_f_pct` : taux d'activité féminin.
3. `no_running_water_pct` : part des ménages sans eau courante.
4. `wood_fuel_pct` : part des ménages utilisant le bois comme combustible.
5. `establishments_per_1000` : nombre d'établissements pour 1 000 habitants.
6. `rural_smod_pop_pct` : part de la population rurale selon la classification territoriale retenue.

Cet axe permet de prendre en compte les conditions socio-économiques et certaines caractéristiques de l'environnement territorial.

### 4.4. Axe D — Enclavement territorial

Cet axe représente les contraintes géographiques et l'accessibilité aux services.

Il comprend six indicateurs :

1. `tt_admin_min_wmean` : temps moyen pondéré d'accès aux services administratifs.
2. `tt_health_min_wmean` : temps moyen pondéré d'accès aux services de santé.
3. `pop_over_30min_any_public_pct` : part de la population située à plus de 30 minutes d'un service public.
4. `slope_wmean_deg` : pente moyenne pondérée.
5. `dist_paved_road_km` : distance à une route revêtue.
6. `dispersed_douar_pop_pct` : part de la population vivant dans des douars dispersés.

Les deux derniers indicateurs sont exclusivement ruraux. Ils ne sont donc pas applicables aux communes urbaines.

## 5. Indicateurs exclus du calcul principal

Certains indicateurs disponibles dans les données communales ne sont volontairement pas intégrés au calcul de l'IVNC.

En particulier, les variables d'utilisation estimée d'Internet, notamment celles dont le nom se termine par `_est_pct` ou `_est_pts`, sont réservées à la validation ou à l'analyse complémentaire.

Cette séparation méthodologique vise à éviter une circularité : une variable utilisée pour évaluer la cohérence de l'indice ne doit pas être directement intégrée à sa construction.

Les indicateurs de contexte, les variables de comptage et certains indicateurs complémentaires sont également exclus du calcul principal lorsqu'ils ne représentent pas directement les dimensions conceptuelles retenues.

## 6. Méthodologie de construction

### 6.1. Orientation des indicateurs

Les indicateurs ne possèdent pas tous le même sens d'interprétation.

Certains indicateurs traduisent une vulnérabilité plus élevée lorsqu'ils augmentent, tandis que d'autres représentent une situation favorable.

Pour assurer la cohérence de l'indice, les indicateurs sont orientés de manière à ce qu'une valeur élevée corresponde systématiquement à une vulnérabilité plus importante.

Les directions sont définies dans le dictionnaire des indicateurs :

- Direction positive (+) : une valeur élevée indique une vulnérabilité plus importante.
- Direction négative (-) : une valeur élevée indique une situation moins vulnérable ; l'indicateur est donc inversé.

### 6.2. Transformations logarithmiques

Certaines variables présentent une distribution asymétrique ou une dispersion importante.

Une transformation logarithmique `log1p` est appliquée aux indicateurs prévus dans la configuration du projet.

Cette transformation permet de réduire l'influence des valeurs très élevées tout en conservant les observations nulles.

### 6.3. Traitement des valeurs extrêmes

Une winsorisation aux percentiles P1 et P99 est appliquée aux valeurs disponibles.

Les valeurs inférieures au premier percentile ou supérieures au 99e percentile sont ramenées aux bornes correspondantes.

Cette opération limite l'influence excessive des observations extrêmes sur la normalisation.

### 6.4. Normalisation min-max

Après orientation et traitement des valeurs extrêmes, les indicateurs sont normalisés entre 0 et 1 selon la formule :

\[
X_{norm}=\frac{X-X_{\min}}{X_{\max}-X_{\min}}
\]

Dans cette échelle :

- 0 représente la situation la moins vulnérable observée.
- 1 représente la situation la plus vulnérable observée.

Lorsque toutes les observations disponibles possèdent la même valeur, l'indicateur normalisé est fixé à zéro.

### 6.5. Traitement des valeurs manquantes

Le traitement des valeurs manquantes dépend de la nature de chaque indicateur.

Les valeurs manquantes des deux indicateurs mobiles suivants sont imputées par la moyenne des communes disponibles :

- `mobile_dl_mbps_wmed`
- `mobile_lat_ms_wmed`

Pour les indicateurs exclusivement ruraux, les communes urbaines conservent une valeur manquante. Cette absence signifie que l'indicateur n'est pas applicable à leur situation territoriale ; elle ne doit pas être interprétée comme une valeur nulle.

Pour l'indicateur `fixed_dl_mbps_wmed`, l'absence de mesure fixe est traitée, dans le calcul principal, comme une vulnérabilité maximale après normalisation.

### 6.6. Pondération des observations de faible qualité statistique

Les observations signalées par le statut `low_sample` reçoivent un poids de 0,5 au lieu de 1.

Cette règle vise à réduire leur influence dans le calcul des scores, sans les supprimer complètement.

Les autres observations conservent un poids égal à 1.

## 7. Calcul des scores des axes

Pour chaque commune, le score d'un axe est calculé à partir de la moyenne pondérée des indicateurs disponibles.

La formule générale est :

\[
A_i=\frac{\sum_{j=1}^{m}w_{ij}x_{ij}}{\sum_{j=1}^{m}w_{ij}}
\]

Où :

- \(A_i\) représente le score de l'axe pour la commune \(i\).
- \(x_{ij}\) représente la valeur normalisée de l'indicateur \(j\).
- \(w_{ij}\) représente son poids.
- \(m\) représente le nombre d'indicateurs de l'axe.

Les poids sont ajustés en fonction de la disponibilité des indicateurs. Les valeurs manquantes ne sont donc pas automatiquement assimilées à zéro.

Le pipeline conserve également le nombre d'indicateurs disponibles pour chaque axe à travers les variables `n_indicators_A`, `n_indicators_B`, `n_indicators_C` et `n_indicators_D`.

## 8. Calcul de l'indice global

L'IVNC principal repose sur une pondération égale des quatre axes.

Chaque axe contribue à hauteur de 25 % au score final.

La formule est :

\[
IVNC_i=100\times\frac{A_i+B_i+C_i+D_i}{4}
\]

Où :

- \(A_i\) : score de l'axe Infrastructures numériques.
- \(B_i\) : score de l'axe Capital humain.
- \(C_i\) : score de l'axe Conditions socio-économiques et territoriales.
- \(D_i\) : score de l'axe Enclavement territorial.

L'indice est compris entre 0 et 100 :

- Une valeur proche de 0 indique une vulnérabilité numérique relativement faible.
- Une valeur proche de 100 indique une vulnérabilité numérique relativement élevée.

Le choix d'une pondération égale permet d'éviter qu'un axe domine arbitrairement les autres dans le calcul principal.

## 9. Classification des communes

Les communes sont réparties en cinq classes selon les quintiles de l'IVNC.

Le classement utilise les rangs des scores et distingue les groupes de vulnérabilité.

| Classe | Interprétation |
|---|---|
| 1 | Vulnérabilité la plus faible |
| 2 | Vulnérabilité faible |
| 3 | Vulnérabilité intermédiaire |
| 4 | Vulnérabilité élevée |
| 5 | Vulnérabilité la plus élevée |

Le rang communal est calculé de manière décroissante par rapport au score de l'IVNC :

- Rang 1 : commune la plus vulnérable.
- Rang élevé : commune relativement moins vulnérable.

Les cinq classes comportent des effectifs presque identiques, conformément à la classification par quintiles.

## 10. Profils de vulnérabilité

En complément du score global, chaque commune reçoit un profil dominant.

Trois profils sont définis :

### 10.1. Infrastructure

Ce profil correspond à une vulnérabilité dominée par l'axe A.

Il met en évidence les communes pour lesquelles les contraintes liées aux infrastructures et aux performances numériques constituent la dimension relative la plus importante.

### 10.2. Human

Ce profil correspond à la moyenne des axes B et C.

Il représente les communes pour lesquelles les caractéristiques éducatives, démographiques et socio-économiques constituent la dimension dominante.

### 10.3. Enclavement

Ce profil correspond à l'axe D.

Il concerne les communes pour lesquelles les contraintes d'accessibilité, de relief et de dispersion territoriale sont relativement plus importantes.

Les trois dimensions sont standardisées par Z-score avant l'identification du profil dominant.

Le profil est donc relatif à la distribution régionale des trois dimensions, et ne doit pas être interprété comme une mesure absolue de vulnérabilité.

## 11. Analyse de robustesse par simulations Monte Carlo

### 11.1. Objectif

Une analyse de robustesse est réalisée afin d'évaluer la stabilité des classements communaux face à différentes hypothèses méthodologiques.

Le pipeline exécute 10 000 simulations avec une graine aléatoire fixée à 42 afin de garantir la reproductibilité.

### 11.2. Paramètres variables

Les simulations font varier plusieurs éléments :

- Les poids des quatre axes, tirés selon une distribution de Dirichlet.
- Le retrait aléatoire d'un indicateur à chaque simulation.
- La fiabilité des observations `low_sample`, avec des poids aléatoires compris entre 0,5 et 1.
- Le traitement des mesures fixes absentes.
- Le traitement des indicateurs exclusivement ruraux pour les communes urbaines.

Ces variations permettent d'examiner la sensibilité des résultats aux choix de pondération, à la disponibilité des données et aux hypothèses de traitement.

### 11.3. Indicateurs de robustesse

Pour chaque commune, les simulations produisent :

- `rank_median` : rang médian.
- `rank_p05` : percentile 5 du rang.
- `rank_p95` : percentile 95 du rang.
- `top20_probability` : fréquence d'appartenance aux 20 % des communes les plus vulnérables.
- `robust_top20` : indicateur booléen de robustesse.

Le seuil des 20 % correspond à 30 communes sur 146, selon l'arrondi supérieur utilisé par le code.

Une commune est considérée comme robuste dans le top 20 % lorsque sa probabilité d'appartenance à ce groupe est supérieure ou égale à 80 %.

Cette analyse permet de distinguer les communes dont le classement est relativement stable de celles dont la position dépend davantage des hypothèses méthodologiques.

## 12. Variante fondée sur l'analyse en composantes principales (PCA)

Une variante de l'IVNC est calculée à partir d'une analyse en composantes principales appliquée aux quatre axes.

La procédure comprend :

1. La standardisation des quatre scores.
2. L'extraction de la première composante principale.
3. Le calcul des carrés des contributions de cette composante.
4. La normalisation de ces contributions pour obtenir des poids dont la somme est égale à 1.
5. Le calcul d'un indice alternatif nommé `ivnc_pca`.

Les poids obtenus lors de l'exécution sont les suivants :

| Axe | Poids PCA |
|---|---:|
| A — Infrastructures numériques | 25,7 % |
| B — Capital humain | 25,1 % |
| C — Conditions socio-économiques et territoriales | 28,0 % |
| D — Enclavement territorial | 21,2 % |

La première composante principale explique 74,12 % de la variance des quatre axes standardisés.

Cette variante constitue une analyse complémentaire. Elle ne remplace pas l'indice principal, qui conserve une pondération égale de 25 % par axe.

## 13. Résultats de l'IVNC

### 13.1. Statistiques descriptives

Le fichier final `ivnc_results.csv` contient 146 observations et 23 colonnes.

Les statistiques descriptives de l'indice global sont les suivantes :

| Statistique | Valeur |
|---|---:|
| Nombre de communes | 146 |
| Moyenne | 54,97 |
| Écart-type | 14,39 |
| Minimum | 14,24 |
| Premier quartile | 47,67 |
| Médiane | 59,08 |
| Troisième quartile | 64,63 |
| Maximum | 80,51 |

La moyenne régionale de 54,97 indique une vulnérabilité numérique globale située au milieu supérieur de l'échelle de 0 à 100.

La dispersion des scores montre que les communes présentent des situations contrastées.

### 13.2. Répartition par classe

| Classe | Nombre de communes |
|---|---:|
| Classe 1 | 30 |
| Classe 2 | 29 |
| Classe 3 | 29 |
| Classe 4 | 29 |
| Classe 5 | 29 |
| **Total** | **146** |

Cette répartition résulte de la classification par quintiles et permet de comparer les communes selon cinq niveaux de vulnérabilité.

### 13.3. Répartition par profil dominant

| Profil | Nombre de communes |
|---|---:|
| Infrastructure | 51 |
| Human | 50 |
| Enclavement | 45 |
| **Total** | **146** |

Les trois profils présentent des effectifs relativement proches.

Cette répartition souligne le caractère multidimensionnel de la vulnérabilité numérique dans la région.

### 13.4. Robustesse du top 20 %

| Résultat | Communes |
|---|---:|
| Communes robustes (`robust_top20 = True`) | 16 |
| Communes non robustes (`robust_top20 = False`) | 130 |
| **Total** | **146** |

Seize communes présentent une probabilité d'au moins 80 % d'appartenir au groupe des 20 % les plus vulnérables dans les simulations.

Les autres communes ne satisfont pas ce seuil de robustesse. Cela ne signifie pas nécessairement qu'elles sont peu vulnérables, mais que leur appartenance au groupe prioritaire est moins stable selon les hypothèses simulées.

### 13.5. Disponibilité des variantes

| Variante | Disponibilité |
|---|---|
| IVNC principal | 146 communes |
| IVNC PCA | 146 communes |
| IVNC participatif | Aucune valeur disponible |

L'indice participatif n'a pas été calculé, faute de données de pondération participative collectées. La colonne `ivnc_participative` est conservée dans le fichier de résultats avec des valeurs manquantes.

## 14. Validation externe à partir des données du HCP

### 14.1. Principe de validation

Une validation externe est réalisée au niveau provincial en comparant l'IVNC agrégé par province au taux d'utilisation d'Internet publié par le HCP.

L'IVNC provincial est calculé par une moyenne pondérée par la population communale :

\[
IVNC_p=\frac{\sum_{i\in p}IVNC_i\times Population_i}
{\sum_{i\in p}Population_i}
\]

La comparaison porte sur les huit provinces pour lesquelles les données de référence sont disponibles.

Une relation négative est attendue : les provinces présentant une vulnérabilité numérique plus élevée devraient généralement afficher un taux d'utilisation d'Internet plus faible.

### 14.2. Résultats statistiques

| Indicateur | Résultat |
|---|---:|
| Nombre de provinces | 8 |
| Corrélation de Spearman | -0,952381 |
| Valeur p de Spearman | 0,000260 |
| Corrélation de Pearson | -0,949570 |
| Valeur p de Pearson | 0,000309 |

Les résultats indiquent une forte association négative entre l'IVNC provincial et le taux d'utilisation d'Internet du HCP.

Cette association est cohérente avec l'objectif conceptuel de l'indice.

### 14.3. Résultats par province

| Province | Communes | IVNC pondéré | Taux Internet HCP (%) |
|---|---:|---:|---:|
| Al Hoceima | 36 | 52,32 | 42,4 |
| Chefchaouen | 28 | 57,39 | 39,6 |
| Fahs-Anjra | 7 | 42,70 | 50,4 |
| Larache | 19 | 40,79 | 44,7 |
| M'diq-Fnideq | 5 | 23,03 | 59,8 |
| Ouezzane | 17 | 54,13 | 32,7 |
| Tanger-Assilah | 12 | 18,87 | 68,3 |
| Tétouan | 22 | 31,16 | 55,5 |

Les résultats illustrent la cohérence générale entre les niveaux de vulnérabilité et les taux d'utilisation d'Internet.

Les coefficients de corrélation sont calculés sur l'ensemble des huit provinces. Ils ne représentent pas des corrélations indépendantes pour chaque province.

### 14.4. Limites de la validation

La validation doit être interprétée avec prudence.

Premièrement, elle repose sur huit observations provinciales, ce qui constitue un échantillon limité.

Deuxièmement, les taux estimés d'utilisation d'Internet peuvent partager certaines dimensions avec les indicateurs éducatifs, démographiques et territoriaux intégrés à l'IVNC.

La corrélation observée représente donc un élément de cohérence externe, mais ne constitue pas une preuve indépendante et définitive de validité.

## 15. Limites méthodologiques

Plusieurs limites doivent être prises en considération lors de l'interprétation des résultats.

### 15.1. Disponibilité et qualité des données

Les indicateurs ne présentent pas tous le même niveau de disponibilité et de précision.

Les observations signalées `low_sample` sont pondérées à 0,5, mais cette correction ne supprime pas entièrement l'incertitude statistique.

### 15.2. Imputation des valeurs manquantes

L'imputation par la moyenne pour les deux indicateurs mobiles peut réduire la variabilité observée.

De même, le traitement des données fixes manquantes comme une vulnérabilité maximale constitue une hypothèse méthodologique qui influence les résultats.

### 15.3. Indicateurs exclusivement ruraux

Les indicateurs relatifs à la distance aux routes revêtues et à la dispersion des douars ne sont pas applicables aux communes urbaines.

Le maintien de valeurs manquantes est nécessaire pour éviter de confondre une situation non applicable avec une absence de vulnérabilité.

### 15.4. Choix de pondération

La pondération égale des axes constitue un choix normatif.

La variante PCA permet d'examiner une autre structure de pondération, mais elle dépend de la distribution statistique des axes et ne traduit pas nécessairement les priorités des politiques publiques.

### 15.5. Incertitude des classements

Les intervalles de rang issus des simulations peuvent être larges.

Il est donc préférable d'interpréter les classements avec les indicateurs de robustesse et les profils communaux, plutôt que de considérer chaque rang comme une position définitive.

### 15.6. Absence de pondération participative

L'indice participatif n'est pas disponible dans la version actuelle.

Une consultation des acteurs territoriaux et des populations pourrait permettre de compléter ultérieurement l'approche statistique par une pondération fondée sur les priorités locales.

## 16. Orientations pour l'action publique

Les profils de vulnérabilité peuvent contribuer à orienter les interventions selon les besoins dominants des communes.

### 16.1. Communes à profil Infrastructure

Les interventions peuvent privilégier :

- L'amélioration de la qualité des réseaux.
- Le renforcement de la connectivité fixe et mobile.
- L'identification des zones insuffisamment desservies.
- Le développement de points d'accès publics au numérique.

### 16.2. Communes à profil Human

Les interventions peuvent privilégier :

- Les programmes d'alphabétisation numérique.
- La formation aux usages des services numériques.
- L'accompagnement des populations ayant des difficultés d'accès aux outils numériques.
- Le développement de dispositifs de médiation numérique.

### 16.3. Communes à profil Enclavement

Les interventions peuvent privilégier :

- Le rapprochement des services publics numériques.
- Le développement de solutions d'accès adaptées aux territoires éloignés.
- Le renforcement des dispositifs mobiles de proximité.
- L'amélioration de l'accessibilité aux services administratifs et sanitaires.

Ces orientations constituent des pistes d'intervention à approfondir avec les acteurs territoriaux et les diagnostics locaux.

## 17. Reproductibilité et organisation technique

La construction de l'IVNC est organisée dans le dépôt FractureNum TTA.

Les principaux éléments techniques sont :

| Élément | Fichier |
|---|---|
| Configuration des indicateurs | `src/config.py` |
| Calcul de l'indice | `src/index.py` |
| Données communales harmonisées | `data/processed/communes_features.csv` |
| Dictionnaire des indicateurs | `data/dictionary.csv` |
| Résultats communaux | `data/processed/ivnc_results.csv` |
| Validation provinciale | `data/processed/ivnc_validation.csv` |
| Notebook de présentation | `notebooks/03_index.ipynb` |

La reproductibilité repose notamment sur une graine aléatoire fixée à 42 et sur un nombre de 10 000 simulations Monte Carlo.

Le pipeline conserve les résultats au niveau communal et provincial afin de permettre leur exploitation dans les analyses et visualisations du projet.

## 18. Conclusion

L'Indice de Vulnérabilité Numérique Communale constitue une approche multidimensionnelle pour analyser les disparités numériques dans la région Tanger-Tétouan-Al Hoceïma.

En combinant 21 indicateurs répartis sur quatre axes, il permet de dépasser une lecture limitée aux seules infrastructures de télécommunication et d'intégrer les dimensions humaines, socio-économiques et territoriales.

Les résultats obtenus sur 146 communes mettent en évidence une diversité de situations, avec des scores compris entre 14,24 et 80,51 et trois profils dominants répartis entre les dimensions Infrastructure, Human et Enclavement.

L'analyse Monte Carlo apporte une mesure complémentaire de la stabilité des classements, tandis que la variante PCA permet d'examiner une autre structure de pondération.

Enfin, la validation provinciale révèle une forte corrélation négative entre l'IVNC et les taux d'utilisation d'Internet du HCP. Cette cohérence constitue un résultat encourageant, à interpréter néanmoins au regard du nombre limité de provinces et des recouvrements possibles entre certaines variables.

L'IVNC représente ainsi un outil d'aide à la décision pour identifier les territoires prioritaires, caractériser les formes de vulnérabilité numérique et contribuer à l'élaboration de politiques publiques territorialisées.

---

**Fin du rapport technique — IVNC, FractureNum TTA.**
