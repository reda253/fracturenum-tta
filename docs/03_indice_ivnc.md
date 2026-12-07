# 3. Le score de fragilité numérique (IVNC)

[← Retour au README](../README.md)

Programmes : `src/index.py` et `src/validate_ivnc.py`. Résultats : `data/processed/ivnc_results.csv`.

## 3.1 C'est quoi, ce score ?

L'IVNC (indice de vulnérabilité numérique communale) donne à chaque commune une note de 0 à 100. Plus la note est haute, plus la commune est en difficulté face au numérique.

Attention, ce n'est pas un pourcentage. Une commune à 60 n'a pas « 60 % de fragilité ». Ça veut juste dire qu'elle est plus fragile que la commune du milieu de la région.

Le score ne mesure pas combien de personnes utilisent Internet (cette donnée n'existe pas par commune). Il mesure ce qui rend l'accès difficile : un réseau lent, peu de personnes qui savent lire, des conditions de vie dures, des villages loin de tout.

## 3.2 Les quatre parties du score

On a découpé le score en quatre parties (on dit « axes »), parce que chaque problème demande une solution différente :

| Axe | Ce qu'il regarde | Si c'est le problème, il faut… |
|---|---|---|
| A. Réseau | vitesse d'Internet, nombre de tests | des antennes, de la fibre |
| B. Compétences | lecture, niveau d'études, âge | de la formation |
| C. Conditions de vie | chômage, eau courante, chauffage au bois | une politique sociale |
| D. Isolement | temps de trajet, pente, villages dispersés | des unités mobiles, des centres |

Chaque axe compte pour un quart (25 %). C'est un choix de notre part. On a vérifié avec une autre méthode (plus bas) que ça ne changeait pas grand-chose.

Les chiffres qu'on utilise pour vérifier le score (la pauvreté, l'usage d'Internet estimé) ne sont pas utilisés pour le calculer. Sinon, ce serait comme corriger sa propre copie.

## 3.3 Les 21 indicateurs

Le signe dit dans quel sens lire l'indicateur. « + » : plus c'est haut, plus c'est grave. « − » : plus c'est haut, mieux c'est.

| Axe | Indicateur | Sens | En clair |
|---|---|---|---|
| A | `mobile_dl_mbps_wmed` | − | vitesse de téléchargement sur mobile |
| A | `mobile_lat_ms_wmed` | + | temps de réponse du réseau mobile |
| A | `fixed_dl_mbps_wmed` | − | vitesse d'Internet fixe (ADSL, fibre) |
| A | `mobile_tests_per_1000` | − | nombre de tests de vitesse pour 1 000 habitants (signe d'usage) |
| A | `internet_cafe_per_10k` | − | cybercafés pour 10 000 habitants |
| B | `illiteracy_10p_f_pct` | + | femmes de 10 ans et plus qui ne savent pas lire |
| B | `primary_or_less_pct` | + | personnes qui se sont arrêtées au primaire ou avant |
| B | `reads_french_pct` | − | personnes qui lisent le français |
| B | `pop_60p_pct` | + | personnes de 60 ans et plus |
| C | `unemployment_pct` | + | chômage |
| C | `activity_f_pct` | − | femmes qui travaillent |
| C | `no_running_water_pct` | + | foyers sans eau courante |
| C | `wood_fuel_pct` | + | foyers qui se chauffent au bois |
| C | `establishments_per_1000` | − | entreprises et commerces pour 1 000 habitants |
| C | `rural_smod_pop_pct` | + | part de la population qui vit à la campagne |
| D | `tt_admin_min_wmean` | + | temps de trajet jusqu'à l'administration |
| D | `tt_health_min_wmean` | + | temps de trajet jusqu'à un centre de santé |
| D | `pop_over_30min_any_public_pct` | + | habitants à plus de 30 min de tout service public |
| D | `slope_wmean_deg` | + | pente moyenne du terrain |
| D | `dist_paved_road_km` | + | distance à une route goudronnée (communes rurales seulement) |
| D | `dispersed_douar_pop_pct` | + | habitants vivant dans des douars dispersés (communes rurales seulement) |

Les chiffres détaillés de chaque indicateur sont dans l'annexe A du [rapport PDF](../report/rapport_fracturenum_tta_v1.pdf).

## 3.4 Comment on calcule

Les indicateurs n'ont pas la même unité (des minutes, des Mbit/s, des pourcentages). Pour pouvoir les mélanger, on les met tous sur la même échelle, de 0 à 1. Voici les étapes, avec un exemple :

1. On met tout dans le même sens. Un débit élevé, c'est bien ; un temps de trajet élevé, c'est mal. On retourne les indicateurs « − » pour que, partout, une grande valeur veuille dire « plus fragile ».
2. Pour 5 indicateurs qui ont quelques valeurs énormes (par exemple les cybercafés : presque partout zéro, et ailleurs beaucoup), on utilise un logarithme. Ça réduit l'écart entre les valeurs extrêmes et les autres.
3. On coupe les valeurs les plus extrêmes. Les 1 % les plus hautes et les 1 % les plus basses sont ramenées à une limite, pour qu'une seule commune bizarre ne déforme pas tout.
4. On ramène tout entre 0 et 1. La commune la moins fragile sur cet indicateur reçoit 0, la plus fragile reçoit 1, les autres sont entre les deux.
5. Pour les cases vides : si une commune n'a aucun test mobile, on lui donne la moyenne des autres ; les indicateurs « rural seulement » restent vides pour les villes ; et une commune sans aucun test d'Internet fixe est considérée comme n'ayant pas d'accès fixe.
6. Un chiffre peu fiable (`low_sample`) compte pour moitié.

Ensuite, la note d'un axe est la moyenne de ses indicateurs (en ignorant ceux qui sont vides). Et la note finale est la moyenne des 4 axes, multipliée par 100 :

```
IVNC = 100 × (A + B + C + D) / 4
```

Chaque commune reçoit aussi :
- une classe de 1 à 5 : on range les 146 communes et on fait 5 groupes de même taille ; la classe 5, ce sont les plus fragiles ;
- un rang : 1 pour la plus fragile, 146 pour la moins fragile ;
- un point faible principal : réseau, compétences ou isolement.

## 3.5 Est-ce que le classement est solide ?

Notre score dépend de choix qu'on a faits (le poids de chaque axe, le traitement des cases vides…). On s'est demandé : et si on avait fait d'autres choix ?

Pour répondre, on a refait le calcul 10 000 fois (c'est ce qu'on appelle une simulation « Monte Carlo »). À chaque fois, on change un peu les règles au hasard : les poids des axes bougent, on enlève un indicateur, etc. Puis on regarde si chaque commune garde sa place.

| Ce qu'on a trouvé | |
|---|---|
| En moyenne, le rang d'une commune peut bouger de | 36 places sur 146 |
| Communes qui restent dans les 20 % les plus fragiles dans plus de 8 cas sur 10 | 16 |
| La plus stable | Chakrane (toujours dans les 20 % les plus fragiles) |

Les deux bouts du classement sont solides : Martil reste toujours entre la 144e et la 146e place, Chakrane entre la 1re et la 6e. Au milieu, ça bouge beaucoup. Dire « cette commune est 70e » n'a donc pas beaucoup de sens. Dire « elle est en classe 3 » est plus fiable.

On a aussi essayé une autre façon de choisir les poids, avec une méthode statistique (ACP). Elle donne A 25,7 %, B 25,1 %, C 28,0 %, D 21,2 %. C'est très proche de nos 25 % partout, ce qui nous a rassurés.

## 3.6 Les résultats

| | Score |
|---|---|
| Moyenne de la région | 55,0 |
| Commune la moins fragile | Martil (14,2) |
| Commune du milieu | 59,1 |
| Commune la plus fragile | Chakrane (80,5) |
| Communes au-dessus de 70 | 17 (142 749 habitants) |
| Moyenne des communes rurales / urbaines | 58,9 / 25,5 |

Sur la carte, la fragilité suit à peu près les montagnes : le Rif est foncé, la côte de Tanger et la plaine du Loukkos sont claires. Les provinces les plus fragiles sont Chefchaouen (60,8), Al Hoceïma (59,9) et Ouezzane (59,6). Les moins fragiles sont Tanger-Assilah (40,1) et M'diq-Fnideq (34,0).

La classe 5 (les plus fragiles) compte 29 communes et 274 213 habitants. Elles sont toutes rurales.

![Carte du score sur le site](images/01_accueil.png)

## 3.7 Est-ce que le score dit vrai ?

On ne peut pas comparer le score à l'usage réel d'Internet par commune, puisque ce chiffre n'existe pas. On l'a donc comparé à ce qu'on avait. Une corrélation, c'est un chiffre entre −1 et +1 qui dit si deux choses vont ensemble : près de +1 ou −1, elles vont très bien ensemble ; près de 0, pas du tout.

| On compare le score avec… | Sur | Résultat | Indépendant du score ? |
|---|---|---|---|
| Le manque de moyens de communication (mesuré en 2024) | 146 communes | +0,37 | oui |
| La pauvreté 2024 | 146 communes | +0,81 | non |
| L'usage d'Internet estimé | 146 communes | −0,70 | non |
| L'usage d'Internet publié par le HCP | 8 provinces | −0,95 | en partie |

Ce qu'on en retient :
- La seule comparaison vraiment indépendante (le manque de moyens de communication) va dans le bon sens : plus une commune est fragile selon notre score, plus elle manque de moyens de communication. Le lien est modéré (+0,37), mais il est là.
- Le lien avec la pauvreté est très fort (+0,81), mais il ne faut pas trop s'en vanter : la pauvreté et notre score utilisent en partie les mêmes chiffres.
- Au niveau des provinces, c'est presque parfait (−0,95) : là où notre score est haut, le HCP trouve moins d'usage d'Internet. Mais il n'y a que 8 provinces, donc c'est à prendre avec prudence.

## 3.8 Limites

- Donner 25 % à chaque axe est un choix, pas une vérité.
- Pour les communes sans test mobile, on a utilisé une moyenne. Et 16 communes sans aucun test d'Internet fixe ont été considérées comme sans accès fixe.
- Les villes sont jugées sur moins d'indicateurs d'isolement, puisque deux d'entre eux ne concernent que la campagne.
- Les axes se ressemblent un peu (par exemple, une commune pauvre a souvent aussi un réseau lent). Les conditions de vie pèsent donc un peu plus que prévu.
- Le rang exact est incertain (±36 places). Il ne faut pas s'en servir pour décider qui reçoit un financement.
- On n'a pas pu demander aux acteurs locaux quels axes comptent le plus pour eux.

En pratique, on conseille de ne pas faire de palmarès des 146 communes. Pour choisir où agir, on peut prendre les 29 communes de la classe 5, les 17 communes au-dessus de 70, ou les 16 communes qui restent dans les plus fragiles dans presque toutes les simulations.
