# 4. Typologie des communes

[← Retour au README](../README.md)

Code : `src/clustering.py`. Sorties : `data/processed/typology.csv`, `typology_profiles.csv`, figures `fig_typology_*.png`.

## 4.1 Pourquoi une typologie

L'IVNC dit **à quel point** une commune est fragile. Il ne dit pas **comment**. Deux communes au même score peuvent avoir besoin, l'une d'une antenne 4G, l'autre d'un médiateur numérique. La typologie répond à cette question.

## 4.2 Méthode

- **Entrées** : les 4 axes de l'IVNC, standardisés (pas les 21 indicateurs bruts, trop corrélés).
- **Ward, puis K-means** : Ward donne les étiquettes de départ, K-means les affine (on garde la meilleure inertie entre `n_init = 1` et `n_init = 50`).
- Les types sont **renumérotés par IVNC moyen croissant** : le type 1 est toujours le moins vulnérable.

### Le choix de k

| k | Silhouette | Calinski–Harabasz | Inertie de Ward | ARI médian (bootstrap) |
|---|---|---|---|---|
| 3 | 0,288 | 121,5 | 216,3 | 0,642 |
| **4** | 0,249 | 102,3 | 184,7 | **0,667** |
| 5 | 0,224 | 94,1 | 159,2 | 0,550 |
| 6 | 0,226 | 90,6 | 137,9 | 0,545 |
| 7 | 0,225 | 86,1 | 123,8 | 0,558 |

Silhouette et Calinski–Harabasz préfèrent k = 3. **k = 4 est retenu** parce que :
- c'est le découpage **le plus stable** (ARI médian 0,667) ;
- k = 3 **fusionne** les 34 communes enclavées avec 27 communes « rural sous-équipé » : 61 communes qui demandent des politiques opposées (réseau contre unités mobiles) ;
- k = 3 met aussi 5 communes rurales dans le type urbain.

Aucun k n'atteint le seuil de stabilité de 0,7 : c'est dit, pas caché.

### Stabilité par bootstrap

500 rééchantillonnages, appariement hongrois des étiquettes. ARI médian 0,667. Une commune est **transitoire** si elle garde son type dans moins de 70 % des tirages.

## 4.3 Les quatre types

Scores d'axe de 0 (le moins vulnérable observé) à 1 (le plus vulnérable).

| Type | Nom | Communes | Population | Part | IVNC | A | B | C | D |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Urbain connecté | 20 | 2 617 598 | 65,0 % | 26,95 | 0,45 | 0,26 | 0,26 | 0,11 |
| 2 | Rural moyennement équipé | 39 | 533 192 | 13,2 % | 48,04 | 0,62 | 0,53 | 0,52 | 0,25 |
| 3 | Rural sous-équipé, compétences fragiles | 53 | 461 811 | 11,5 % | 62,70 | 0,76 | 0,72 | 0,67 | 0,36 |
| 4 | Enclavé et sous-équipé | 34 | 417 621 | 10,4 % | 67,35 | 0,78 | 0,61 | 0,68 | 0,62 |

- **Type 1 – Urbain connecté** : Tanger, Tétouan, Larache, Ksar El Kebir, Martil, M'diq… Tous les axes sont bas. Politique : **maintenir** (infrastructure, e-services avancés).
- **Type 2 – Rural moyennement équipé** : plaines et piémonts (Loukkos, périphéries de Tétouan et Tanger, Fahs-Anjra). Politique : **consolider** (couverture et accompagnement de proximité).
- **Type 3 – Rural sous-équipé, compétences fragiles** : surtout Al Hoceïma, Larache, Ouezzane. Le pire axe compétences (B = 0,72). Politique : **équiper et former** (médiation numérique, formation).
- **Type 4 – Enclavé et sous-équipé** : le cœur du Rif (Chefchaouen 15, Al Hoceïma 13). Enclavement 0,62 contre 0,11 pour le type 1. Politique : **désenclaver** (unités mobiles, centres de proximité).

Les types 3 et 4 regroupent **87 communes, toutes rurales, pour 21,9 % des habitants** : la vulnérabilité est un problème de **dispersion**, pas de masse.

![Page Types de communes](images/03_types.png)

Répartition par province :

| Type | Al Hoc. | Chefch. | Fahs | Larache | M'diq | Ouezz. | Tanger | Tétouan |
|---|---|---|---|---|---|---|---|---|
| 1 | 4 | 1 | 2 | 2 | 3 | 1 | 5 | 2 |
| 2 | 5 | 5 | 5 | 4 | 1 | 2 | 6 | 11 |
| 3 | 14 | 7 | 0 | 13 | 1 | 10 | 1 | 7 |
| 4 | 13 | 15 | 0 | 0 | 0 | 4 | 0 | 2 |

## 4.4 Ce que dit la stabilité

| Type | Stabilité moyenne | Communes transitoires | Lecture |
|---|---|---|---|
| 1 | 0,917 | 2 | frontière fiable |
| 2 | 0,849 | 8 | frontière floue |
| 3 | 0,798 | 14 | frontière la plus floue |
| 4 | 0,919 | 2 | frontière fiable |

**26 communes sur 146 sont transitoires.** Les moins stables : Hjar Ennhal (0,358), Ksar El Majaz (0,442), Zarkt (0,480), Lamjaara (0,498), Arbaa Taourirt (0,504).

Conséquence : le type peut servir de critère aux deux extrêmes, pas au milieu. Pour les communes transitoires, la politique doit rester progressive et réversible.

## 4.5 Une politique par type

| Type | Priorité | Instrument principal | Échéance |
|---|---|---|---|
| 1 | maintenir | e-services, accompagnement | continu |
| 2 | consolider | couverture et maison de services | court terme |
| 3 | équiper et former | médiation numérique, formation | moyen terme |
| 4 | désenclaver | unités mobiles, centres de proximité | prioritaire |

## 4.6 Limites

- **MAUP** : Tanger est petite et dense, les communes de montagne sont immenses.
- **Stabilité sous le seuil** (0,667 < 0,7) : les types intermédiaires sont des tendances.
- La typologie hérite des choix de l'indice (dont les poids égaux).
- Aucune variable de comportement : les types décrivent l'accès, pas les pratiques.
