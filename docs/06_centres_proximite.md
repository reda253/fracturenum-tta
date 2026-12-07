# 6. Implantation des centres de proximité numériques

[← Retour au README](../README.md)

Code : `src/optimize.py`, `src/optimize_figures.py`, `src/pmedian.py`. Sorties : `data/processed/optimization_results.parquet`, `lscp_results.csv`, `pmedian_results.csv`, `centres_selected.csv`, figures `fig_opt_*.png`.

## 6.1 Choisir des bâtiments, pas classer des communes

Un **centre de proximité numérique** = un bâtiment public **qui existe déjà** (école, collège, poste, maison des jeunes…) équipé d'une connexion, d'ordinateurs et d'un médiateur.

Ce n'est pas un classement de communes : une commune très vulnérable peut être à 5 minutes d'un bon bâtiment dans la commune voisine. C'est un problème de **réseau et de temps de trajet**.

## 6.2 Demande et candidats

| Objet | Volume | Définition |
|---|---|---|
| Grappes de demande | 3 434 | grappes d'habitat de la grille de population, ≥ 50 habitants |
| Population modélisée | 3 836 146 | 95,2 % de la population légale |
| Population exclue | 194 076 | 4,8 %, grappes de moins de 50 habitants |
| Candidats | 1 229 | équipements publics OSM, dans 135 communes |
| Candidats restreints | 231 | 103 bâtiments non scolaires + une école par commune |
| Couples accessibles | 991 800 | grappe ↔ candidat à moins de 90 min |

Temps de trajet routiers, en voiture (matrice `travel_matrix.parquet`). 11 communes n'ont aucun candidat.

## 6.3 Les modèles

- **MCLP** (couverture maximale, modèle principal) : choisir N sites pour couvrir le plus de poids possible à moins de T minutes. Le poids d'une grappe = `population × IVNC / 100` : on compte des **personnes vulnérables**. La variante poids = population est gardée pour comparer.
- **LSCP** (recouvrement) : combien de sites faut-il pour couvrir tout le monde ? Donne le coût de l'universalité (variante à 99 %).
- **p-median** : minimiser le temps moyen de trajet (modèle de comparaison).

Résolution **exacte** avec PuLP + CBC : sur les 480 résolutions de la grille, l'écart de dualité est nul partout.

Le jeu restreint (231 sites) donne **exactement** la même couverture que le jeu complet (1 229) jusqu'à N = 17, et moins de 0,15 point d'écart au pire (N = 30).

**Comparaison à l'intuition** : 3 règles naïves au même N — un site dans la commune la plus peuplée de chaque province ; les N communes les plus peuplées ; 1 000 tirages au hasard. On compare à la meilleure des trois.

## 6.4 Couverture et gain (T = 15 min, poids vulnérabilité)

| N | MCLP | Meilleure règle naïve | Gain |
|---|---|---|---|
| **10** | **72,0 %** (2 762 636 hab.) | 64,8 % (plus grandes communes) | **+7,3 pts, 278 600 hab.** |
| 20 | 77,0 % (2 954 378 hab.) | 73,3 % (plus peuplée de chaque province) | +3,7 pts, 143 500 hab. |

- Au hasard, 10 centres n'atteignent que 44,0 %.
- Plafond géographique à 15 min : 86,8 % de la population.
- Les **3 premiers centres** apportent 61,8 % ; ensuite environ +1,5 point par centre, et seulement +0,5 entre 10 et 20.
- Le gain de l'optimisation est **plus grand quand le budget est petit**.

## 6.5 Le prix de l'équité

| À N = 10 | Population atteinte | Sites communs |
|---|---|---|
| Poids population | 72,4 % (2 778 172 hab.) | — |
| Poids vulnérabilité | 72,0 % (2 762 636 hab.) | 6 sur 10 |

Viser les personnes vulnérables coûte **0,6 %** de couverture (15 500 personnes) et change 4 bâtiments sur 10. Coût négligeable.

## 6.6 Le résultat le plus fort : l'inégalité d'accès

| Poids | Part atteignable à 15 min | Sites pour 99 % de l'atteignable | Sites pour 100 % |
|---|---|---|---|
| Population | 86,8 % | 86 | 139 |
| Vulnérabilité | 74,7 % | 96 | 139 |

Les personnes vulnérables sont **12 points moins accessibles** que la population générale. La fracture n'est pas seulement dans l'usage d'Internet : elle est aussi dans la géographie des services.

## 6.7 Robustesse

16 scénarios (2 jeux de candidats × 4 seuils × 2 poids). Les 8 provinces sont présentes dès N = 10, sans quota. Mais l'identité exacte des bâtiments dépend des hypothèses : à N = 10, seuls **2 sites** sont retenus dans au moins la moitié des scénarios — les postes d'**Ouezzane Rouida** et de **Teroual** (province d'Ouezzane).

→ La province à servir est sûre ; le bâtiment doit être confirmé sur le terrain.

## 6.8 Deux objectifs, deux réseaux : MCLP contre p-median

| N = 10, poids vulnérabilité | MCLP | p-median |
|---|---|---|
| Population à moins de 15 min | **72,0 %** | 64,0 % |
| Temps moyen (demande complète) | 36,7 min | 24,4 min |
| Temps moyen sur la population commune (94,3 %) | 25,1 min | 19,9 min |
| Sites communs | — | 2 sur 10 |

Le p-median gagne du temps moyen mais perd 8 points de couverture à 15 min : il sert les vallées et abandonne la montagne. Le choix du critère est une **décision politique** ; le modèle chiffre son prix.

## 6.9 Les dix sites retenus

Scénario principal : T = 15 min, jeu restreint, poids vulnérabilité. « Robustesse » = part des 16 scénarios où le site est retenu.

| Site | Bâtiment | Commune | Province | Robustesse |
|---|---|---|---|---|
| S00003 | Municipal Ajdir | Ajdir | Al Hoceïma | 25 % |
| S00050 | Poste Ouezzane Rouida | Ouezzane | Ouezzane | 100 % |
| S00140 | École – Assilah | Assilah | Tanger-Assilah | 25 % |
| S00251 | École Houman El Fetouaki | Zouada | Larache | 37,5 % |
| S00344 | Collège Assayida Al Horra | Saddina | Tétouan | 6 % |
| S00585 | Lycée Oued El Makhazine | Ksar El Kebir | Larache | 25 % |
| S00608 | École Dar Akoubaa | Bab Taza | Chefchaouen | 25 % |
| S00651 | École Ibn Arroumi | Bni Said | Tétouan | 25 % |
| S00933 | École Bni Ouassine | Al Bahraoyine | Fahs-Anjra | 25 % |
| S01042 | École Keddana | Allyene | M'diq-Fnideq | 12,5 % |

Liste complète : `data/processed/centres_selected.csv`.

## 6.10 Ce qui reste hors de portée

À N = 10, **1 073 510 habitants (28 % de la demande modélisée)** sont à plus de 15 minutes d'un centre : l'intérieur du Rif et les 11 communes sans candidat. Couvrir tout le monde demanderait 139 sites → il faut des **unités mobiles**.

## 6.11 Coût d'ouverture (simulateur)

Le simulateur du site estime le coût d'ouverture des N centres, à partir de projets publics réels au Maroc publiés dans la presse (`data/centre_costs.csv`) :
- **nouveau bâtiment** : 2 à 3 millions de dirhams (Tan-Tan 2024, Khénifra 2024, Oulad Ayad 2025) ;
- **bâtiment existant à équiper** : environ 100 000 dirhams (Access Center de Loudaya, Marrakech, 2026).

Seul le coût d'ouverture est compté (pas le personnel ni la connexion annuelle). Ces prix ne servent pas au score, seulement au simulateur.

## 6.12 Limites

- **Couverture ≠ fréquentation** : être à moins de 15 min ne garantit pas l'usage.
- **Tanger = un seul point de demande** (1,38 M hab.) : la couverture urbaine est surestimée.
- **Lacunes OSM** : le modèle ne peut pas proposer un bâtiment non cartographié.
- 194 076 habitants dans des grappes < 50 habitants sont exclus.
- Temps routiers en voiture ; la marche n'est qu'une variante.
- Modèle statique : ni capacité des centres, ni évolution de la demande.

## 6.13 Recommandation

- **10 centres en première phase**, 20 en seconde (décision d'équité, pas d'efficacité : +5 points seulement).
- Engager **tout de suite** les 2 sites robustes (Ouezzane Rouida, Teroual).
- Confirmer les 8 autres **par une visite de terrain**.
- Traiter la population hors de portée par des **unités mobiles**.
