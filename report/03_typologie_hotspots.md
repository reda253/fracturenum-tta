# 3. Typologie des communes et grappes spatiales

> Section du rapport — version du 1er décembre 2026. Chiffres produits par
> `src.clustering`, `src.spatial` et `src.maps`, relus dans
> `notebooks/04_typology_hotspots.ipynb`. Graine 42, 500 rééchantillonnages,
> 9 999 permutations, classes LISA après correction de Benjamini–Hochberg.

## 3.1 Deux questions que l'indice ne tranche pas

L'IVNC répond à « à quel point une commune est-elle vulnérable ? ». Il ne dit ni
**comment** elle l'est, ni **où** la vulnérabilité se concentre. Deux communes au même
score peuvent avoir besoin d'une antenne 4G dans un cas et d'un médiateur numérique dans
l'autre ; deux communes également vulnérables peuvent être isolées ou former un bloc
compact. Cette section traite ces deux questions avec les mêmes données que l'indice.

Le champ couvert est celui des 146 communes de la région, soit **4 030 222 habitants**
(table communale RGPH 2024). L'IVNC moyen vaut **54,97**, le médian **59,08**, et les
scores s'étalent de **14,24** (Martil) à **80,51** (Chakrane).

## 3.2 Méthode de la typologie

### 3.2.1 Quatre axes standardisés, pas quarante indicateurs

La typologie ne travaille pas sur les indicateurs bruts : elle prend les **quatre axes
de l'IVNC** (`axis_A` à `axis_D` de `ivnc_results.csv`) et les standardise
(`StandardScaler`). Chaque axe pèse donc autant dans la distance, et aucun ne domine
par sa variance. Clustériser quarante indicateurs corrélés produirait du bruit à
quarante dimensions ; clustériser les axes produit des groupes interprétables.

### 3.2.2 Ward, puis K-means

1. Une classification hiérarchique de Ward fournit les étiquettes initiales.
2. Leurs barycentres servent de départ à K-means (`n_init = 1`), et une seconde
   exécution (`n_init = 50`) est conservée si son inertie est plus faible.
3. Les types sont enfin **renumérotés par IVNC moyen croissant** : le type 1 est toujours
   le moins vulnérable, ce qui stabilise les libellés d'une exécution à l'autre.

### 3.2.3 Le choix de k

Trois critères sont calculés pour k = 3 à 7, puis confrontés à la stabilité mesurée par
bootstrap (§3.2.4) :

| k | Silhouette | Calinski–Harabasz | Inertie de Ward | ARI médian |
|---|---|---|---|---|
| 3 | **0,288** | **121,5** | 216,3 | 0,642 |
| **4** | 0,249 | 102,3 | 184,7 | **0,667** |
| 5 | 0,224 | 94,1 | 159,2 | 0,550 |
| 6 | 0,226 | 90,6 | 137,9 | 0,545 |
| 7 | 0,225 | 86,1 | 123,8 | 0,558 |

La silhouette et Calinski–Harabasz préfèrent k = 3. **k = 4 est retenu** pour trois
raisons vérifiables :

- c'est le découpage **le plus stable** (ARI médian 0,667, contre 0,642 à k = 3 et 0,55
  au-delà) ;
- k = 3 **fusionne les deux groupes les plus vulnérables** : les 34 communes
  « enclavées » rejoignent 27 communes « rural sous-équipé », soit un groupe de 61
  communes aux politiques opposées (couverture réseau contre unités mobiles) ;
- k = 3 fait aussi passer 5 communes rurales moyennement équipées dans le type urbain,
  qui recevraient alors une politique de maintenance inadaptée.

Chaque type retenu garde au moins **20 communes**, au-dessus du plancher de 8 fixé pour
qu'un groupe porte une politique publique. Aucun k du scan n'atteint le seuil de 0,7 :
c'est dit et assumé au §3.4, plutôt que masqué par un choix de k flatteur.

### 3.2.4 Stabilité par bootstrap

Cinq cents rééchantillonnages avec remise : on retire des communes au hasard, on
réajuste le même k, on prédit **toutes** les communes avec le modèle réajusté, puis on
compare aux étiquettes principales après appariement hongrois. Deux mesures en sortent :

- l'**ARI** de chaque tirage, qui juge la partition dans son ensemble ;
- la **stabilité par commune**, part des tirages où elle garde son type ;
  `transitional = type_stability < 0,7`.

Résultat : ARI médian **0,667**, moyenne 0,677, dixième percentile 0,430, quatre-vingt-
dixième 0,943. Seuls **45,2 %** des tirages dépassent 0,7. La partition est donc stable
en moyenne, mais pas au sens du seuil du plan : la frontière entre les types
intermédiaires est floue, et le rapport le dit.

## 3.3 Les quatre types

| Type | Libellé | Communes | Population | Part | IVNC moyen | A | B | C | D |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Urbain connecté | 20 | 2 617 598 | 65,0 % | 26,95 | 0,45 | 0,26 | 0,26 | 0,11 |
| 2 | Rural moyennement équipé | 39 | 533 192 | 13,2 % | 48,04 | 0,62 | 0,53 | 0,52 | 0,25 |
| 3 | Rural sous-équipé, compétences fragiles | 53 | 461 811 | 11,5 % | 62,70 | 0,76 | **0,72** | 0,67 | 0,36 |
| 4 | Enclavé et sous-équipé | 34 | 417 621 | 10,4 % | 67,35 | **0,78** | 0,61 | 0,68 | **0,62** |

La typologie n'est pas une juxtaposition de « genres » de communes : c'est un
**gradient d'intensité**, avec deux extrémités nettes et deux groupes intermédiaires.

- **Type 1 — Urbain connecté** (20 communes, 2,62 M d'habitants, 65 % de la population).
  Les grandes villes et leurs couronnes : Tanger, Tétouan, Larache, Ksar El Kebir,
  Martil, M'diq. Seize communes urbaines et quatre rurales. Tous les axes sont bas, en
  particulier l'enclavement (D = 0,11). La politique est celle du maintien : entretenir
  l'infrastructure et développer les services en ligne avancés, sans nouvel
  investissement lourd.
- **Type 2 — Rural moyennement équipé** (39 communes, 0,53 M, 13,2 %). Les plaines et
  les piémonts : Loukkos, périphéries de Tétouan et de Tanger, littoral de Fahs-Anjra,
  quelques communes de piémont à Chefchaouen. Une seule commune urbaine. Profil
  intermédiaire sur les quatre axes : c'est le groupe où la couverture et
  l'accompagnement de proximité suffisent.
- **Type 3 — Rural sous-équipé, compétences fragiles** (53 communes, 0,46 M, 11,5 %).
  Al Hoceima, Larache et Ouezzane en fournissent 37. C'est le type où l'axe
  **compétences (B = 0,72) est le plus dégradé de tous** : la médiation numérique et la
  formation y comptent autant que le réseau.
- **Type 4 — Enclavé et sous-équipé** (34 communes, 0,42 M, 10,4 %). Le cœur du Rif :
  Chefchaouen (15), Al Hoceima (13), Ouezzane (4), Tétouan (2). Le plus vulnérable en
  moyenne (67,35), avec l'axe A le plus haut (0,78) et surtout un axe **D à 0,62**,
  contre 0,11 pour le type 1. C'est le seul groupe où l'enclavement est un problème en
  soi : unités mobiles et centres de proximité, pas seulement des mâts.

Les types 1 et 2 concentrent **78 % de la population sur 40 % des communes** ; les types
3 et 4 rassemblent 87 communes, toutes rurales, pour 21,9 % des habitants. La
vulnérabilité n'est donc pas un problème de masse : c'est un problème de dispersion.

## 3.4 Ce que dit la stabilité

**26 communes sur 146 (17,8 %)** changent de type dans plus de 30 % des tirages. Elles ne
sont pas réparties au hasard : 14 appartiennent au type 3 et 8 au type 2, contre 2 dans
chacun des types extrêmes. Autrement dit, **les extrêmes sont fiables** (stabilité
moyenne 0,917 pour le type 1 et 0,919 pour le type 4) et **le milieu est flou**
(0,798 pour le type 3, 0,849 pour le type 2).

Les cinq communes les moins stables sont Hjar Ennhal (0,358), Ksar El Majaz (0,442),
Zarkt (0,480), Lamjaara (0,498) et Arbaa Taourirt (0,504) : des communes de bordure,
entre deux profils. La conséquence pour l'action publique est directe : le type peut
servir de **critère d'éligibilité aux deux extrêmes**, pas au milieu. Pour les 26
communes transitoires, la politique doit être progressive et réversible, décidée après
diagnostic local.

## 3.5 La vulnérabilité est-elle concentrée ?

Le test global de Moran répond à la question avant même la cartographie. Les poids
spatiaux sont ceux de la contiguïté **Queen**, standardisés en ligne : aucune île, 2 à 9
voisins par commune, 5,10 en moyenne. Sur l'IVNC :

- **I de Moran = 0,509**, p = 0,0001 (9 999 permutations), z = 9,86.

La vulnérabilité est donc **fortement structurée dans l'espace** : une commune ressemble
à ses voisines bien plus qu'au hasard ne le voudrait. Ce n'est pas une surprise pour un
territoire rifain, mais c'est une contrainte de méthode : une commune ne peut pas être
traitée comme un point isolé, et une politique communale ignore les effets de bord.

Le classement des variables est instructif : l'**enclavement (axe D) est le plus
concentré** (I = 0,670), devant l'usage d'Internet estimé (0,640) ; l'équipement
(A, 0,460) et les compétences (B, 0,418) le sont modérément. Les **conditions
socio-économiques (axe C) sont les moins concentrées** (I = 0,331) : la pauvreté est un
phénomène de ménage, présent partout, pas un phénomène de territoire. C'est ce qui
justifie des réponses distinctes : une réponse géographique pour A et D, une réponse de
médiation et de formation pour B, et pour C une politique sociale qui ne peut pas être
territorialisée à l'échelle communale.

## 3.6 Grappes LISA et lecture pour l'action

Le Moran local (LISA) est calculé sur l'IVNC, puis corrigé par la procédure de
Benjamini–Hochberg au seuil de 5 % : le seuil retenu est **0,0065**. Sans cette
correction, environ 7 communes sur 146 seraient « significatives » par hasard. Après
correction, **19 communes** le sont :

| Classe | Sens | Communes | Action |
|---|---|---|---|
| HH | vulnérable parmi des vulnérables | **11** | programme provincial ou intercommunal |
| LL | favorisée parmi des favorisées | **8** | pôles d'appui, relais des services |
| HL | poche vulnérable en zone favorisée | 0 | action locale ciblée |
| LH | pôle favorisé en zone vulnérable | 0 | site naturel pour un centre |

**Les 11 communes HH** forment un bloc de 10 communes contiguës dans le Rif —
Abdelghaya Souahel, Bni Ahmed Imoukzan, Bni Bouchibet, Bni Bounsar, Bni Rzine, Issaguen,
Ketama, Ouaouzgane, Taghzout, Tamorot — plus Sidi Bouzineb, isolée. Huit sont en
province d'Al Hoceima, trois à Chefchaouen. Elles rassemblent **142 381 habitants
(3,5 % de la population)** pour un IVNC moyen de **69,25**. Dix appartiennent au type 4,
une au type 3 : la grappe est homogène en vulnérabilité, presque homogène en type.

**Les 8 communes LL** sont deux grappes littorales : Tanger, Gueznaia, Laaouama,
Al Bahraoyine et Ksar Sghir d'un côté ; M'diq, Martil et Mallalienne de l'autre. Leur
IVNC va de 14,2 à 41,9. Ce sont les pôles déjà équipés, où un centre de proximité joue
le rôle de **relais** vers l'intérieur, pas de rattrapage.

Deux contrôles confirment la lecture :

- **Getis–Ord Gi\*** : les **11 communes HH sur 11** sont aussi des points chauds
  significatifs. LISA et Gi\* ne se contredisent pas.
- **KNN-6** (6 plus proches voisins au lieu de la contiguïté) : 18 communes changent de
  classe — 6 perdent leur statut, 12 le gagnent, aucune ne permute entre HH et LL. Les
  grappes sont donc robustes dans leur localisation, mais leur **périmètre exact dépend
  du voisinage retenu** : à lire comme des tendances fortes, pas comme des étiquettes
  définitives.

Enfin, un résultat négatif qu'il faut assumer : **l'IVNC ne produit aucune commune LH ni
HL** après correction. L'idée, séduisante sur le papier, d'un « pôle favorisé entouré de
communes vulnérables » qui serait un site naturel pour un centre **n'est pas soutenue par
les données**. Le choix des centres ne peut donc pas venir de la carte LISA : il vient de
l'optimisation de la section 4, qui raisonne sur les bâtiments et les temps de trajet.

## 3.7 Les quatre axes et le croisement avec l'usage d'Internet

| Variable | Moran's I | Seuil FDR | Significatives | HH | LL | HL / LH |
|---|---|---|---|---|---|---|
| **IVNC** | 0,509 | 0,0065 | 19 | 11 | 8 | 0 / 0 |
| Axe A — infrastructure | 0,460 | 0,0045 | 13 | 4 | 8 | 1 / 0 |
| Axe B — compétences | 0,418 | 0,0068 | 20 | 11 | 9 | 0 / 0 |
| Axe C — socio-économique | 0,331 | 0,0003 | **0** | 0 | 0 | 0 / 0 |
| Axe D — enclavement | **0,670** | 0,0099 | 29 | 17 | 12 | 0 / 0 |
| Usage d'Internet estimé | 0,640 | 0,0123 | 36 | 17 | 18 | 1 / 0 |
| Écart de genre (analphabétisme) | 0,624 | 0,0134 | 39 | 22 | 16 | 0 / 1 |

Trois lectures :

- **L'axe C ne produit aucune grappe significative** (seuil FDR 0,0003, le plus bas du
  tableau) : son Moran's I est le plus faible des quatre axes. La pauvreté est réelle
  mais **diffuse** ; elle ne se lit pas au niveau communal.
- **L'axe B se concentre aussi** (11 HH, 9 LL), mais sur un autre gradient : les HH sont
  majoritairement à Larache (6) et à Al Hoceima (3). Les compétences se dégradent donc
  dans des communes qui ne sont pas les plus mal équipées — un argument pour traiter
  séparément réseau et médiation.
- **L'axe D est le plus structuré** (17 HH, 12 LL) : l'enclavement est le fait
  géographique dominant de la région, et c'est lui qui porte la carte.

Le LISA bivarié croise l'IVNC et l'usage d'Internet estimé (2 HH, 15 LH, 3 LL, 16 HL).
Les **16 HL** sont des communes vulnérables dont le voisinage est peu connecté :
Ouezzane (14) et Larache (2) les fournissent toutes. C'est la **double peine** — la
commune est vulnérable et son environnement l'est aussi — donc la cible prioritaire
d'une action de médiation. Les **15 LH** sont au contraire le littoral déjà connecté
(Tanger, Assilah, Martil, M'diq) : communes peu vulnérables, entourées de voisines à
fort usage d'Internet. Ce résultat est indicatif : l'usage d'Internet communal est
**estimé** par petite aire, pas observé.

## 3.8 Le standard cartographique

Les neuf figures de cette section, comme les cartes de l'optimisation, sortent d'un
**module unique**, `src/maps.py`, appelé par `src.clustering`, `src.spatial`,
`src.optimize_figures` et `src.pmedian`. C'est une décision de méthode autant que
d'esthétique : deux cartes produites par deux codes différents ne se comparent pas, et
un jury lit une carte avant de lire un tableau.

Les règles sont fixées une fois :

- **palette de vulnérabilité** séquentielle orange, cinq classes en quintiles
  (`#FDF1DE → #F6C89A → #E8935C → #C25A2C → #7E2A10`) ;
- **couleurs LISA** conventionnelles : HH `#d7191c`, LL `#2c7bb6`, HL `#fdae61`,
  LH `#abd9e9`, non significatif `#eeeeee` ;
- **contours des provinces** en trait sombre sur toutes les cartes, valeurs manquantes en
  gris clair, pas d'axes, flèche du nord, échelle de 20 km, ligne de source
  (« Source : HCP RGPH 2024, Ookla, OSM — calculs FractureNum ») ;
- export **200 dpi** dans `data/processed/`.

| Figure | Contenu | Section |
|---|---|---|
| `fig_typology_k.png` | silhouette, Calinski–Harabasz, coude de Ward | 3.2.3 |
| `fig_typology_dendrogram.png` | dendrogramme et ligne de coupe | 3.2.3 |
| `fig_typology_profiles.png` | chaleur des axes moyens par type | 3.3 |
| `fig_typology_map.png` | les quatre types sur la région | 3.3 |
| `fig_lisa_map.png` | grappes LISA de l'IVNC | 3.6 |
| `fig_moran_scatter.png` | diagramme de Moran (IVNC contre son décalage) | 3.5 |
| `fig_lisa_axes.png` | LISA sur les quatre axes | 3.7 |
| `fig_lisa_types_side_by_side.png` | LISA et typologie côte à côte | 3.6 |
| `fig_gender_gap_hotspots.png` | grappes de l'écart de genre | 3.7 |

## 3.9 Limites

- **MAUP et tailles communales.** Tanger est petite et très dense, les communes de
  montagne sont immenses : une commune isolée significative ne fait pas une politique.
  La lecture doit rester régionale.
- **Stabilité sous le seuil.** L'ARI médian de k = 4 vaut 0,667 pour un seuil de 0,7, et
  aucun k du scan ne l'atteint. Les types intermédiaires sont des **tendances**, pas des
  étiquettes ; 26 communes sont explicitement transitoires.
- **Correction FDR et plancher de permutation.** Avec 999 permutations, la plus petite
  p-value possible (0,001) dépassait le seuil de Benjamini–Hochberg (0,00034) : aucune
  commune ne pouvait être significative, quel que soit le signal. Le module tourne à
  **9 999 permutations** (plancher 0,0001) et refuse un seuil inatteignable. L'axe C
  reste à zéro, mais c'est un résultat, pas un bug.
- **Aucune commune LH ni HL sur l'IVNC.** Les sites « naturels » pour un centre de
  proximité ne sortent pas de la carte LISA ; c'est l'optimisation qui les choisit.
- **Usage d'Internet estimé.** Les taux communaux sont issus d'une estimation sur petite
  aire calibrée sur les totaux provinciaux : le LISA bivarié est indicatif.
- **Contiguïté Queen.** Elle ignore les barrières physiques et les distances ; le contrôle
  KNN-6 montre que 18 communes changent de classe selon le voisinage.
- **Le niveau communal masque l'intra-communal.** Les douars d'une même commune peuvent
  être à des heures de marche l'un de l'autre ; c'est pourquoi l'optimisation travaille
  sur 3 434 grappes d'habitat et non sur 146 communes.

## 3.10 Ce que cela change pour la décision

| Type | Priorité | Instrument principal | Échéance |
|---|---|---|---|
| 1 — Urbain connecté | maintenir | e-services, accompagnement | continu |
| 2 — Rural moyennement équipé | consolider | couverture + maison de services | court terme |
| 3 — Rural sous-équipé | équiper et former | médiation numérique, formation | moyen terme |
| 4 — Enclavé et sous-équipé | désenclaver | unités mobiles, centres de proximité | prioritaire |

Trois conséquences opérationnelles :

1. **Un programme rifain, pas 146 projets.** Les 11 communes HH forment un bloc contigu
   de 10 communes (plus une isolée) : un programme provincial ou intercommunal y est plus
   efficace qu'un saupoudrage, et la carte LISA fournit son périmètre.
2. **Deux politiques distinctes dans le rural vulnérable.** Le type 3 a besoin de
   compétences, le type 4 d'accès physique. Les fusionner — ce que fait k = 3 — revient à
   choisir un seul instrument pour deux problèmes.
3. **Le milieu doit rester réversible.** Pour les 26 communes transitoires, l'affectation
   à un type ne doit pas conditionner un droit : la politique doit pouvoir changer de
   cible sans changer de budget.

Ces résultats préparent la section 4 : la typologie dit **quel instrument**, les grappes
disent **où**, et l'optimisation dit **quel bâtiment**.

## 3.11 Reproductibilité

```bash
python -m src.clustering      # typology.csv, typology_profiles.csv, 4 figures
python -m src.spatial         # hotspots.csv, hotspots_global.csv, 5 figures
pytest tests/test_clustering.py tests/test_spatial.py tests/test_maps.py
```

- Entrées : `data/processed/ivnc_results.csv`, `communes_features.csv`,
  `communes_features.gpkg`.
- Sorties : `typology.csv` (146 lignes), `typology_profiles.csv` (4 lignes),
  `hotspots.csv` (146 lignes), `hotspots_global.csv` (7 variables).
- Graines fixes : 42 pour le clustering et les permutations ; les résultats sont
  identiques d'une exécution à l'autre.
- Tests : **31 passés** sur les trois modules (typologie, spatial, cartographie).
- Notebook : `notebooks/04_typology_hotspots.ipynb`, 25 cellules exécutées.
- Colonnes documentées dans `data/dictionary.csv` (couches `clustering` et `spatial`).
