# 4. Implantation des centres de proximité numériques

> Section du rapport — version du 28 novembre 2026. Chiffres produits par `src.optimize`
> et relus dans `notebooks/05_optimize.ipynb`. Pondération principale : vulnérabilité
> (IVNC), seuil principal : 15 minutes, jeu de candidats restreint.

## 4.1 Le problème : choisir des bâtiments, pas classer des communes

L'indice de vulnérabilité répond à « à quel point ? » et la typologie à « vulnérable
comment ? ». Il reste la question opérationnelle : **où implanter les centres de
proximité numériques ?** Ce n'est pas un classement de communes. Une commune très
vulnérable peut déjà se trouver à cinq minutes d'un bâtiment public adapté dans la
commune voisine ; une commune peu vulnérable peut abriter le seul équipement à une
heure de marche de trois douars. La localisation est un problème de réseau, pas de
palmarès.

Le problème est **discret par construction** : le programme ne construit pas, il équipe
des bâtiments existants. Le jeu de candidats est donc l'ensemble des équipements
publics cartographiés dans OpenStreetMap — postes, maisons des jeunes, bibliothèques,
administrations et écoles — soit 1 229 sites dans 135 communes. Onze communes n'en ont
aucun, ce qui est déjà une information.

La demande est représentée par les **3 434 grappes d'habitat** issues de la grille de
population calibrée, soit **3 836 146 habitants** (95,2 % de la population légale ; les
grappes de moins de 50 habitants, 194 076 personnes, sont exclues). Chaque grappe est
reliée aux candidats par la matrice de temps de trajet routier, limitée aux couples de
moins de 90 minutes (991 800 couples). Trois grappes ne rejoignent aucun site.

## 4.2 Méthode

### 4.2.1 Deux modèles classiques, une pondération de vulnérabilité

Le modèle principal est le **problème de couverture maximale** (MCLP). Avec
`a_ij = 1` si la grappe *i* est à moins de T minutes du site *j*, on maximise

    Σ w_i y_i   sous   y_i ≤ Σ_{j∈N_i} x_j,   Σ_j x_j = N,   x_j ∈ {0,1}

où `y_i` indique qu'une grappe est couverte. Le poids `w_i` vaut
`pop_i × IVNC_i / 100` : ce sont des **personnes vulnérables**, et non des personnes.
La variante `w_i = pop_i` est conservée dans toute l'analyse de sensibilité, ce qui
permet de chiffrer le prix de l'équité.

Le second modèle est le **problème de recouvrement** (LSCP) : combien de sites faut-il
pour couvrir tout le monde ? Il fournit le coût de l'universalité, c'est-à-dire le prix
des derniers points de couverture. Une variante à 99 % du poids **atteignable** évite
qu'une poignée de grappes isolées ne dicte le nombre de centres.

Les deux modèles sont résolus exactement (PuLP + CBC) : sur les 480 résolutions de la
grille, l'écart de dualité est nul partout. Aucun résultat présenté ici n'est une
solution approchée.

### 4.2.2 Le jeu de candidats restreint

Pour rester réaliste et rapide, le jeu principal retient **231 sites** : les 103
bâtiments non scolaires et **une école par commune**, choisie comme celle qui atteint
le plus d'habitants en 15 minutes. Le jeu complet (1 229 sites) sert de contrôle : à
T = 15 et à N = 10, il donne **exactement** la même couverture que le jeu restreint
(72,015916 % de la population, au chiffre près). L'écart reste nul jusqu'à N = 17,
puis croît lentement : +0,03 point à N = 20 et +0,14 point à N = 30 en population
(+0,13 en poids de vulnérabilité). Le plan espérait « ne perdre presque rien » ; aux
budgets plausibles le jeu de 231 sites ne perd rien, et moins de 0,15 point au pire.

### 4.2.3 Preuve de valeur

Un modèle d'optimisation ne vaut que par sa comparaison à l'intuition. Trois règles
naïves sont évaluées au même N : un site dans la commune la plus peuplée de chaque province, un site dans les N
communes les plus peuplées, et 1 000 tirages aléatoires. La comparaison retenue est
celle de la **meilleure des trois**, et elle change avec N.

### 4.2.4 Pourquoi cette famille de modèles

Le choix découle de la décision, pas l'inverse. Le problème est **discret** — on équipe des
bâtiments existants, on n'en construit pas —, il doit produire **des sites et un nombre de
centres**, et il doit être **auditable**. Cela écarte les classements de communes (ils ne
disent pas quel bâtiment), les méthodes multicritères (aucune interaction spatiale), les
modèles de localisation continue (des coordonnées au milieu d'un champ), la localisation
capacitée et les modèles gravitaires (capacité et fréquentation non mesurées),
l'apprentissage supervisé (aucune étiquette de réussite d'un centre) et les
métaheuristiques (CBC prouve l'optimalité en secondes). Restent le MCLP pour la décision,
le LSCP pour le coût de l'universalité, et les règles naïves comme contrefactuel.

## 4.3 Résultats

### 4.3.1 Couverture et gain

| N | MCLP (% population) | Meilleure règle naïve | Gain |
|---|---|---|---|
| 10 | **72,0 %** (2 762 636 hab.) | 64,8 % (plus grandes communes) | **+7,3 pts ≈ 278 600 hab.** |
| 20 | 77,0 % (2 954 378 hab.) | 73,3 % (plus peuplée de chaque province) | +3,7 pts ≈ 143 500 hab. |

Le gain se réduit quand N augmente : l'optimisation se justifie surtout à petit budget,
là où le choix du bâtiment compte le plus (courbe `fig_opt_marginal.png`, barres
`fig_opt_vs_naive.png`). À N = 10, la règle aléatoire atteint 44,0 %
de la population, soit 28 points de moins.

Le plafond géographique à 15 minutes est de **86,8 % de la population**. Passer de 10 à
30 centres ajoute 8,2 points pour trois fois plus de bâtiments : la partie efficace de
la courbe est donc bien avant 30.

### 4.3.2 Le prix de l'équité

| À N = 10 | Population atteinte | Sites communs |
|---|---|---|
| Pondération population | 72,4 % (2 778 172 hab.) | — |
| Pondération vulnérabilité | 72,0 % (2 762 636 hab.) | **6 sur 10** |

Pondérer par la vulnérabilité coûte **15 500 personnes sur 2,8 millions**, soit 0,6 %,
et change quatre bâtiments. Le recouvrement des deux solutions croît avec N (4/5 à
N = 5, 6/10 à 10, 13/20, 25/30) : les deux objectifs convergent quand le réseau se
densifie. Ce résultat justifie de retenir la vulnérabilité comme pondération principale,
puisque son coût en couverture est négligeable au regard de sa cohérence avec le mandat.

### 4.3.3 Le résultat le plus fort : l'inégalité d'accès

| | Part atteignable à 15 min | Sites pour 99 % de l'atteignable | Sites pour 100 % |
|---|---|---|---|
| Population | **86,8 %** | 86 | 139 |
| Vulnérabilité | **74,7 %** | **96** | 139 |

Les deux lignes sont reproductibles depuis `lscp_results.csv`, qui porte désormais les
pondérations `ivnc` et `population` ; le nombre de sites pour 100 % est le même (139)
dans les deux cas, comme la théorie l'exige puisque la contrainte couvre tous les points
atteignables.

**Les personnes vulnérables sont structurellement moins accessibles** : douze points de
moins que la population générale. Autrement dit, la fracture n'est pas seulement dans
l'usage d'Internet ; elle est aussi dans la géographie de l'offre. Couvrir 99 % des
personnes vulnérables atteignables demande 96 centres, contre 86 si l'on raisonne en
population. C'est l'argument le plus direct en faveur d'un ciblage explicite.

### 4.3.4 Robustesse

Seize scénarios (2 jeux de candidats × 4 seuils × 2 pondérations) ont été résolus. Le
réseau recommandé est stable dans sa géographie — les huit provinces sont représentées
dès N = 10 — mais l'identité exacte des bâtiments dépend des hypothèses : seuls
**2 sites** résistent à au moins la moitié des scénarios à N = 10 (deux postes de la
province d'Ouezzane), 7 à N = 20. Ce n'est pas une faiblesse du modèle mais une
information pour la décision : la province à servir est certaine, le bâtiment à équiper
doit être confirmé sur le terrain.

### 4.3.5 Deux objectifs, deux réseaux

Le MCLP maximise le nombre de personnes à moins de 15 minutes ; il ignore la différence
entre 16 et 88 minutes. Un **p-median** fait l'inverse : il minimise le temps de trajet
moyen. Les deux réseaux ne se ressemblent pas. À N = 10 et sous pondération de
vulnérabilité, ils ne partagent que **2 bâtiments sur 10** ; à N = 20, 7 sur 20.

Carte : `fig_opt_pmedian.png`.

| N = 10, pondération vulnérabilité | MCLP | p-median |
|---|---|---|
| Population à moins de 15 min | **72,0 %** | 64,0 % |
| Temps moyen pondéré (demande complète) | 36,7 min | **24,4 min** |
| Temps moyen sur la population commune (94,3 %) | 25,1 min | **19,9 min** |
| Temps médian | — | 21,2 min |
| P95 | — | 69,0 min |
| Sites communs | — | 2 sur 10 |

Les deux réseaux sont évalués sur les mêmes métriques dans `pmedian_results.csv`
(`mean_min` vs `mclp_mean_min`, `coverage15_pop_pct` vs `mclp_coverage15_pop_pct`),
donc le tableau ci-dessus est reproductible depuis le dépôt.

**Ce que l'écart contient.** Le temps moyen dépend du traitement des habitants hors de
portée, chargés à 120 minutes. Sur la population atteinte **par les deux réseaux** — donc
la même population pour les deux, 94,3 % des habitants — l'écart tombe de 12,3 à
**5,2 minutes** : 19,9 contre 25,1 minutes à N = 10. Le reste de l'écart vient de ce que
le p-median laisse moins de monde hors de portée (0,6 % contre 5,6 % pour le MCLP), pas
d'une vitesse supérieure. **La différence robuste reste la couverture à 15 minutes :
64,0 % contre 72,0 %.**

Le p-median gagne **12,3 minutes** de temps moyen et perd huit points de couverture à
15 minutes. **Sous pondération de vulnérabilité, son réseau couvre même moins de
population à 15 minutes que la règle naïve des plus grandes communes (64,8 %)** — alors
qu'en pondération de population il la dépasse (67,6 % contre 64,8 %). Optimiser la
distance moyenne ne donne donc pas un meilleur service : cela optimise autre chose.

Quatre grappes n'ont aucun candidat dans le jeu restreint, contre trois dans le jeu
complet : l'écart vient de la restriction aux 231 sites, pas d'une contradiction avec le
§4.1.

Ce résultat est l'argument le plus clair en faveur du choix d'objectif. Le service placé
est un point d'accès : ce qui compte est d'être à moins de quinze minutes, pas de
minimiser une moyenne **tirée vers le haut par les habitants les plus éloignés** — un
réseau peut améliorer la moyenne en abandonnant la queue, ce qui est exactement
l'inverse d'une politique d'accès. Le choix du critère est donc une décision de politique
publique, et le chiffrage de son prix — huit points de couverture pour 12,3 minutes —
appartient au débat démocratique, pas au modèle.

### 4.3.6 Les dix sites et leur lecture

La carte `fig_opt_sites_map.png` place les dix bâtiments retenus sur le fond de
vulnérabilité ; la liste complète, avec commune et classe, est dans
`centres_selected.csv`. Les huit provinces sont représentées dès N = 10, sans contrainte
géographique : c'est le résultat de la pondération, pas d'un quota. Deux bâtiments
seulement résistent à toutes les hypothèses (`fig_opt_no_regret.png`) : les postes
d'Ouezzane Rouida et de Teroual, tous deux en province d'Ouezzane. Les huit autres doivent
être confirmés par une visite de terrain.

### 4.3.7 Ce que coûtent les centres

Le modèle compte des bâtiments ; un décideur compte des dirhams. Faute de prix officiel
d'un centre numérique au Maroc, le coût d'ouverture est tiré de **projets publics réels**
dont le coût a été publié (`data/centre_costs.csv`, articles vérifiés le 6 décembre 2026) :

| Projet | Lieu, année | Coût (MAD) | Ce que couvre le coût |
|---|---|---|---|
| [Centre d'ouverture pour les enfants et les jeunes (INDH)](https://aujourdhui.ma/societe/fquih-ben-salah-une-serie-de-projets-de-developpement-et-daction-sociale-voit-le-jour) | Oulad Ayad (Fquih Ben Salah), 2025 | plus de 3 000 000 | construction et équipement |
| [Maison des jeunes Oum Er-Rbia](https://industries.ma/khenifra-inauguration-et-lancement-de-plusieurs-projets-de-developpement/) | Khénifra, 2024 | 3 000 000 | non précisé |
| [Maison des jeunes avec salle informatique](https://www.communesmaroc.com/en/province/tan-tan/articles/view/2024/12/tan-tan-inauguration-d-une-maison-des-jeunes-a-tan-tan-pour-pres-de-2-mdh) | Tan-Tan, 2024 | 1 955 000 | non précisé |
| [Access Center (INDH 90 %)](https://dpress.ma/fr/2026/09/01/marrakech-access-center-un-espace-de-proximite-pour-renforcer-les-competences-des-jeunes/) | Loudaya (Marrakech), 2026 | 97 568 | équipement seul |

Deux scénarios en découlent : un **nouveau bâtiment** coûte de 1,96 à 3 millions de
dirhams, un **bâtiment existant équipé** environ 97 600 dirhams. Les sites candidats du
modèle sont déjà des bâtiments publics (postes, écoles, maisons des jeunes) : le second
scénario est le plus proche du projet, le premier sert de borne haute.

| N = 10 (T = 15 min, pondération IVNC) | Nouveau bâtiment | Bâtiment existant |
|---|---|---|
| Coût d'ouverture | 19,6 à 30 M MAD | 0,98 M MAD |
| Par habitant atteint (2 762 600) | 7,1 à 10,9 MAD | 0,35 MAD |

L'optimisation se lit aussi en argent. Pour atteindre autant d'habitants que les dix
centres optimisés, la meilleure règle naïve (« plus grandes communes ») en demande
**seize** : six centres de plus, soit **11,7 à 18 millions de dirhams** d'économie dans le
scénario « nouveau bâtiment » (37,5 % du budget). À N = 20, aucune règle naïve n'atteint
la même couverture, même avec 30 centres. Le simulateur du site affiche ces chiffres pour
tout N (`costs.json`, produit par `src/costs.py`).

## 4.4 Ce qui reste hors de portée

À N = 10, **1 073 510 habitants** (28,0 % de la demande modélisée) sont à plus de
15 minutes d'un centre (`fig_opt_uncovered.png`). Ce résidu n'est pas aléatoire : il correspond à l'intérieur du
Rif et aux onze communes dépourvues de candidat. Il justifie deux réponses
complémentaires : des centres fixes là où la densité le permet, des **unités mobiles**
là où la couverture universelle exigerait 139 sites.

## 4.5 Limites

- **Couverture ≠ fréquentation.** Être à moins de 15 minutes ne garantit pas l'usage :
  la couverture est une borne haute, pas une prévision. La médiation et l'accompagnement
  sont donc aussi importants que l'implantation.
- **Tanger est un point de demande unique** (1,38 million d'habitants) : un seul site
  couvre toute l'agglomération, ce qui surestime la couverture urbaine. Un découpage plus
  fin changerait les chiffres urbains, pas la recommandation rurale.
- **Onze communes sans candidat** et des lacunes OSM en milieu rural (corrélation de
  0,07 entre distances HCP et OSM pour l'école primaire, cf. PR #8) : le modèle ne peut
  pas proposer un bâtiment qui n'est pas cartographié.
- **194 076 habitants (4,8 %)** vivent dans des grappes de moins de 50 habitants,
  exclues des points de demande ; **3 grappes** ne rejoignent aucun site en 90 minutes.
- Les temps sont **routiers, en voiture** ; la marche n'est traitée qu'en variante.
- Le modèle est **statique** : ni capacité des centres, ni évolution de la demande.
- **Le coût est un ordre de grandeur** (§4.3.7) : quatre projets connus par la presse,
  hors de la région, et seulement le coût d'ouverture. Le fonctionnement annuel
  (animateur, connexion, entretien) n'est pas compté, et un chantier en montagne peut
  coûter plus cher.

## 4.6 Recommandation

Retenir **10 centres** comme première phase, et 20 comme seconde. Le rendement
marginal ne justifie pas N = 10 : les trois premiers centres apportent 61,8 % de la
population, puis chaque centre ajoute environ 1,5 point, et 0,5 point entre 10 et 20.
N = 10 se justifie par la couverture territoriale — un peu plus d'un centre par
province, les huit provinces représentées — et par le gain maximal sur la règle naïve
(+7,3 points). Passer à 20 est une décision d'équité territoriale, pas d'efficacité :
la couverture ne gagne que cinq points. Enfin, le critère retenu est lui-même un choix :
un réseau qui minimiserait la distance moyenne couvrirait 64,0 % de la population à
15 minutes au lieu de 72,0 % (§4.3.5). Les deux bâtiments robustes (Ouezzane Rouida, Teroual) peuvent être engagés
immédiatement ; les huit autres doivent être confirmés par une visite de terrain, en
priorité dans les communes où la donnée OSM est la plus incomplète. Enfin, la population
hors de portée à 15 minutes doit être traitée par des unités mobiles : c'est la
conclusion que la carte du résidu rend difficile à contester.
