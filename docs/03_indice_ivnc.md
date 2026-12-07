# 3. L'indice de vulnérabilité numérique communale (IVNC)

[← Retour au README](../README.md)

Code : `src/index.py`, `src/validate_ivnc.py`. Sorties : `data/processed/ivnc_results.csv`, `ivnc_validation*.csv`.

## 3.1 Ce que l'indice est (et n'est pas)

L'IVNC est un score de **0 à 100** : plus il est haut, plus la commune est fragile face au numérique.

- Ce n'est **pas un pourcentage** : 60 veut dire « plus vulnérable que la médiane régionale », pas « 60 % de vulnérabilité ».
- Il mesure des **conditions d'accès**, pas l'usage réel (qui n'existe pas par commune).
- Il est **descriptif, pas causal**.

Trois choix :
- **Quatre axes** plutôt qu'un seul indicateur : A Infrastructures, B Compétences, C Conditions socio-économiques, D Enclavement. Chaque axe = un levier d'action différent.
- **Poids égal** (25 % par axe), assumé comme un choix normatif. Une variante PCA sert de contrôle.
- Les variables qui servent à **valider** (usage estimé, pauvreté) sont **exclues** du calcul, pour éviter la circularité.

## 3.2 Les 21 indicateurs

« Sens + » : une valeur haute = plus vulnérable.

| Axe | Indicateur | Sens | Ce qu'il mesure |
|---|---|---|---|
| A | `mobile_dl_mbps_wmed` | − | débit mobile pondéré par la population |
| A | `mobile_lat_ms_wmed` | + | latence mobile |
| A | `fixed_dl_mbps_wmed` | − | débit fixe |
| A | `mobile_tests_per_1000` | − | intensité d'usage mobile |
| A | `internet_cafe_per_10k` | − | accès public payant |
| B | `illiteracy_10p_f_pct` | + | analphabétisme féminin (10 ans et +) |
| B | `primary_or_less_pct` | + | niveau primaire ou moins |
| B | `reads_french_pct` | − | lecture du français |
| B | `pop_60p_pct` | + | part des 60 ans et + |
| C | `unemployment_pct` | + | chômage |
| C | `activity_f_pct` | − | activité féminine |
| C | `no_running_water_pct` | + | ménages sans eau courante |
| C | `wood_fuel_pct` | + | chauffage au bois |
| C | `establishments_per_1000` | − | densité d'établissements économiques |
| C | `rural_smod_pop_pct` | + | part de population rurale (GHS-SMOD) |
| D | `tt_admin_min_wmean` | + | temps d'accès à l'administration |
| D | `tt_health_min_wmean` | + | temps d'accès à la santé |
| D | `pop_over_30min_any_public_pct` | + | population à plus de 30 min d'un service public |
| D | `slope_wmean_deg` | + | pente moyenne |
| D | `dist_paved_road_km` | + | distance à une route revêtue (rural seulement) |
| D | `dispersed_douar_pop_pct` | + | population en douars dispersés (rural seulement) |

Statistiques de chaque indicateur : annexe A du [rapport PDF](../report/rapport_fracturenum_tta_v1.pdf).

## 3.3 Le calcul, en six étapes

1. **Orientation** : chaque indicateur est retourné si besoin pour qu'une valeur haute = plus vulnérable (sens lu dans `data/dictionary.csv`).
2. **Log** : `log(1 + x)` sur 5 indicateurs très asymétriques (latence, tests/1 000 hab., cybercafés, bois, population à +30 min).
3. **Winsorisation** aux percentiles 1 et 99.
4. **Normalisation min-max** dans [0, 1] : 0 = situation la moins vulnérable observée, 1 = la plus vulnérable.
5. **Valeurs manquantes** : les 2 indicateurs mobiles sont imputés par la moyenne ; les indicateurs ruraux restent vides pour les villes ; l'absence de débit fixe compte comme vulnérabilité maximale.
6. **Faibles échantillons** : une observation `low_sample` pèse 0,5 au lieu de 1.

Score d'un axe = moyenne pondérée des indicateurs **disponibles** (les poids sont renormalisés, un vide n'est jamais un zéro).

```
IVNC = 100 × (A + B + C + D) / 4
```

Chaque commune reçoit aussi :
- une **classe** de 1 à 5 (quintiles ; 5 = la plus vulnérable) ;
- un **rang** (1 = la plus vulnérable) ;
- un **profil dominant** : Infrastructure, Humain ou Enclavement.

## 3.4 Robustesse : 10 000 simulations Monte Carlo

À chaque tirage (graine 42) : poids des axes tirés selon une loi de Dirichlet, un indicateur retiré au hasard, poids `low_sample` entre 0,5 et 1, traitement des vides tiré au sort.

| Résultat | Valeur |
|---|---|
| Largeur médiane de l'intervalle de rang à 90 % | 36 rangs sur 146 |
| Communes robustes dans le top 20 % (probabilité > 80 %) | 16 |
| Commune la plus robuste | Chakrane (probabilité 1,000) |

Les extrêmes sont solides (Martil reste entre 144 et 146, Chakrane entre 1 et 6). Le milieu est incertain : **un rang 70 n'est pas fiable, une classe l'est davantage.**

**Variante PCA** : la 1re composante explique 74,1 % de la variance. Poids obtenus : A 25,7 %, B 25,1 %, C 28,0 %, D 21,2 % — proches du poids égal.

## 3.5 Résultats

| Statistique | IVNC |
|---|---|
| Moyenne | 54,97 |
| Écart-type | 14,39 |
| Minimum | 14,24 (Martil) |
| Médiane | 59,08 |
| Maximum | 80,51 (Chakrane) |
| Communes avec IVNC ≥ 70 | 17 (142 749 habitants) |
| Moyenne rurale / urbaine | 58,85 / 25,52 |

- La vulnérabilité suit **le relief** : le Rif central et oriental est foncé, le littoral tangérois et la plaine du Loukkos sont clairs.
- Provinces les plus vulnérables : Chefchaouen (60,8), Al Hoceïma (59,9), Ouezzane (59,6). Les moins : Tanger-Assilah (40,1), M'diq-Fnideq (34,0).
- Classe 5 : **29 communes, 274 213 habitants, toutes rurales.**

![Carte de l'IVNC sur le site](images/01_accueil.png)

## 3.6 Validation externe

| Cible | Échelle | Corrélation | IC 95 % | Indépendante ? |
|---|---|---|---|---|
| Privation de communication observée | 146 communes | +0,373 | [0,211 ; 0,523] | oui |
| Pauvreté monétaire 2024 | 146 communes | +0,809 | [0,726 ; 0,871] | non |
| Indice de pauvreté multidimensionnelle | 146 communes | +0,810 | [0,727 ; 0,871] | non |
| Usage d'Internet estimé | 146 communes | −0,698 | [−0,781 ; −0,584] | non |
| Usage d'Internet observé (HCP) | 8 provinces | **−0,952** (p = 0,00026) | — | partiellement |

Trois leçons :
1. **La seule cible indépendante confirme le sens** (+0,373).
2. **Les fortes corrélations ne sont pas des preuves** : pauvreté et usage estimé partagent des entrées avec l'indice.
3. **À l'échelle provinciale, la relation est presque parfaite** (−0,952 sur 8 points).

## 3.7 Limites

- Poids égaux = choix normatif (la PCA le conforte sans le prouver).
- Imputation des 2 indicateurs mobiles ; débit fixe absent compté comme vulnérabilité maximale (16 communes).
- Les villes sont jugées sur un axe D plus court.
- Axes corrélés (A–C 0,67 ; B–C 0,78) : l'axe socio-économique pèse un peu plus en pratique.
- Intervalle médian de 36 rangs : le rang exact ne peut pas servir de critère d'éligibilité.
- Pas de pondération participative (pas possible dans le temps du datathon).

**Pour la décision** : ne pas faire un palmarès, mais viser trois groupes — les 29 communes du dernier quintile, les 17 communes au-dessus de 70, et les 16 communes robustes dans le top 20 %.
