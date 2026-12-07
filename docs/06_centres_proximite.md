# 6. Où ouvrir les centres de proximité

[← Retour au README](../README.md)

Programmes : `src/optimize.py`, `src/optimize_figures.py` et `src/pmedian.py`. Résultats : `data/processed/centres_selected.csv` et les autres fichiers `opt_*` et `*_results.csv`.

## 6.1 Le principe

Un centre de proximité numérique, dans ce projet, c'est un bâtiment public qui existe déjà (une école, une poste, une maison des jeunes…), dans lequel on installe une connexion, des ordinateurs et une personne pour aider les habitants.

On ne choisit pas des communes, on choisit des bâtiments. Pourquoi ? Parce qu'une commune très fragile peut très bien être à 5 minutes d'une bonne école située dans la commune voisine. Ce qui compte pour un habitant, c'est le temps qu'il met pour arriver au centre, pas la commune où le centre se trouve.

## 6.2 Les données utilisées

| Quoi | Combien | Explication |
|---|---|---|
| Groupes d'habitations | 3 434 | on a regroupé les habitants en petits groupes d'au moins 50 personnes, à partir de la carte de population |
| Habitants pris en compte | 3 836 146 | 95 % de la population |
| Habitants laissés de côté | 194 076 | 5 %, qui vivent dans des groupes de moins de 50 personnes |
| Bâtiments possibles | 1 229 | les bâtiments publics présents dans OpenStreetMap, dans 135 communes |
| Bâtiments gardés pour le calcul principal | 231 | 103 bâtiments qui ne sont pas des écoles, plus la meilleure école de chaque commune |

Pour chaque groupe d'habitations, on connaît le temps de trajet en voiture vers chaque bâtiment (jusqu'à 90 minutes). 11 communes n'ont aucun bâtiment public dans OpenStreetMap.

## 6.3 Comment l'ordinateur choisit

Imaginons qu'on ait le budget pour 10 centres. Il y a 1 229 bâtiments possibles. Le nombre de façons d'en choisir 10 est énorme, on ne peut pas toutes les essayer à la main. On demande donc à un programme de trouver la meilleure combinaison. C'est ce qu'on appelle une « optimisation ».

On a utilisé trois façons de poser la question :
- La principale (MCLP) : « Quels N bâtiments choisir pour que le plus de gens possible soient à moins de 15 minutes d'un centre ? » On compte en priorité les personnes des communes fragiles : une personne compte plus si sa commune a un score élevé.
- La deuxième (LSCP) : « Combien de centres faut-il pour que tout le monde soit à moins de 15 minutes ? » Ça donne le prix de « couvrir tout le monde ».
- La troisième (p-median), pour comparer : « Quels bâtiments choisir pour que le temps de trajet moyen soit le plus court ? »

Le programme (PuLP avec le solveur CBC) trouve la vraie meilleure réponse, pas une approximation.

On a fait le calcul principal avec 231 bâtiments, pour aller plus vite. On a vérifié avec les 1 229 : jusqu'à 17 centres, le résultat est exactement le même. Au-delà, la différence est minuscule (moins de 0,15 point).

Pour savoir si l'optimisation sert vraiment à quelque chose, on l'a comparée à des règles simples qu'un humain pourrait suivre :
- mettre un centre dans les plus grandes villes ;
- mettre un centre dans la commune la plus peuplée de chaque province ;
- choisir au hasard (on l'a fait 1 000 fois).

## 6.4 Résultats

Avec un trajet de 15 minutes maximum :

| Nombre de centres | Notre choix | Meilleure règle simple | Gain |
|---|---|---|---|
| 10 | 72,0 % des habitants (2 762 636) | 64,8 % (grandes villes) | +7,3 points, soit 278 600 personnes de plus |
| 20 | 77,0 % (2 954 378) | 73,3 % (plus peuplée de chaque province) | +3,7 points, soit 143 500 personnes de plus |

Quelques repères :
- En choisissant 10 bâtiments au hasard, on n'atteint que 44 % des habitants.
- Même avec une infinité de centres, on ne peut pas dépasser 86,8 % à 15 minutes : certains habitants sont trop loin de tout bâtiment public.
- Les 3 premiers centres font déjà la plus grosse partie du travail (61,8 %). Ensuite, chaque centre en plus ajoute environ 1,5 point, puis seulement 0,5 point entre 10 et 20.
- L'optimisation fait la plus grande différence quand on a peu de centres. Quand le budget est petit, chaque bâtiment compte.

## 6.5 Donner la priorité aux communes fragiles, ça coûte combien ?

| Avec 10 centres | Habitants atteints | Bâtiments en commun |
|---|---|---|
| Si on compte tout le monde pareil | 72,4 % (2 778 172) | |
| Si on donne la priorité aux communes fragiles | 72,0 % (2 762 636) | 6 sur 10 |

Donner la priorité aux communes fragiles fait perdre seulement 0,6 % de couverture (15 500 personnes) et change 4 bâtiments sur 10. Pour nous, ça vaut clairement le coup.

## 6.6 Le résultat qui nous a le plus marqués

| | Part qu'on peut atteindre à 15 min | Centres pour atteindre presque tout le monde (99 %) | Centres pour atteindre tout le monde |
|---|---|---|---|
| Toute la population | 86,8 % | 86 | 139 |
| Personnes des communes fragiles | 74,7 % | 96 | 139 |

Les personnes des communes fragiles sont 12 points moins faciles à atteindre que le reste de la population. Elles vivent plus loin des bâtiments publics. Autrement dit, elles ont un double problème : moins de connexion, et plus loin des services.

## 6.7 Est-ce que le choix des bâtiments est solide ?

On a refait le calcul avec 16 hypothèses différentes (temps de trajet de 15, 30, 45 ou 60 minutes, avec 231 ou 1 229 bâtiments, avec ou sans priorité aux communes fragiles).

Bonne nouvelle : les 8 provinces ont toujours au moins un centre dès qu'on en ouvre 10, sans qu'on l'ait imposé.

Mais le choix exact des bâtiments change selon les hypothèses. Avec 10 centres, seuls 2 bâtiments sont choisis dans au moins la moitié des cas : les postes d'Ouezzane Rouida et de Teroual, tous les deux dans la province d'Ouezzane. On peut donc être sûr de la zone à servir, mais le bâtiment précis doit être vérifié sur place.

## 6.8 Deux façons de voir : couvrir ou rapprocher

| Avec 10 centres | Couvrir le plus de monde (MCLP) | Réduire le trajet moyen (p-median) |
|---|---|---|
| Habitants à moins de 15 minutes | 72,0 % | 64,0 % |
| Trajet moyen | 36,7 min | 24,4 min |
| Bâtiments en commun | | 2 sur 10 |

Les deux méthodes donnent des réseaux très différents. Réduire le trajet moyen favorise les vallées, où il y a beaucoup de monde, et laisse tomber la montagne. Couvrir le plus de monde à 15 minutes est plus juste pour les zones isolées. Choisir entre les deux, c'est une décision politique ; notre travail montre ce que chaque option coûte.

## 6.9 Les dix bâtiments choisis

Calcul principal : 15 minutes, 231 bâtiments, priorité aux communes fragiles. La dernière colonne dit dans combien des 16 hypothèses le bâtiment est choisi.

| Bâtiment | Commune | Province | Choisi dans |
|---|---|---|---|
| Municipal Ajdir | Ajdir | Al Hoceïma | 25 % des cas |
| Poste Ouezzane Rouida | Ouezzane | Ouezzane | 100 % des cas |
| École, Assilah | Assilah | Tanger-Assilah | 25 % |
| École Houman El Fetouaki | Zouada | Larache | 37,5 % |
| Collège Assayida Al Horra | Saddina | Tétouan | 6 % |
| Lycée Oued El Makhazine | Ksar El Kebir | Larache | 25 % |
| École Dar Akoubaa | Bab Taza | Chefchaouen | 25 % |
| École Ibn Arroumi | Bni Said | Tétouan | 25 % |
| École Bni Ouassine | Al Bahraoyine | Fahs-Anjra | 25 % |
| École Keddana | Allyene | M'diq-Fnideq | 12,5 % |

La liste complète est dans `data/processed/centres_selected.csv`.

## 6.10 Les habitants qui restent loin

Avec 10 centres, 1 073 510 habitants (28 %) restent à plus de 15 minutes d'un centre. Ce sont surtout les habitants de l'intérieur du Rif et des 11 communes sans bâtiment public connu. Pour les atteindre tous avec des centres fixes, il faudrait 139 centres, ce qui n'est pas réaliste. Pour eux, la bonne solution est plutôt une unité mobile (un véhicule équipé qui passe dans les villages).

## 6.11 Combien ça coûte

Le simulateur du site estime aussi le prix d'ouverture des centres. On s'est basé sur quatre vrais projets publics au Maroc dont le prix a été publié dans la presse. Un nouveau bâtiment coûte entre 1,96 et 3 millions de dirhams ; équiper un bâtiment qui existe déjà coûte environ 97 600 dirhams.

Pour les 10 centres : entre 19,6 et 30 millions de dirhams si on construit, ou environ 1 million si on équipe des bâtiments existants. Ça fait 35 centimes par habitant atteint. La meilleure règle simple aurait besoin de 16 centres pour toucher autant de monde : notre choix évite 6 centres, soit 11,7 à 18 millions de dirhams en bâtiments neufs.

Le détail (sources, calcul, autres nombres de centres) est dans [09_cout_des_centres.md](09_cout_des_centres.md).

## 6.12 Limites

- Habiter à moins de 15 minutes d'un centre ne veut pas dire qu'on ira. Ce chiffre est un maximum, pas une prévision du nombre de visiteurs.
- Tanger compte comme un seul point (1,38 million d'habitants), ce qui rend la couverture des villes un peu trop belle.
- Le programme ne peut pas choisir un bâtiment qui n'est pas dans OpenStreetMap.
- 194 076 habitants, qui vivent dans des groupes de moins de 50 personnes, ne sont pas comptés.
- Les temps de trajet sont calculés en voiture. À pied ou en transport en commun, ce serait plus long.
- Le modèle ne tient pas compte du nombre de places dans chaque centre, ni de l'évolution de la population.
- Le prix des centres est un ordre de grandeur : il vient de quatre projets connus par la presse, hors de la région, et ne compte que l'ouverture.

## 6.13 Ce qu'on recommande

Ouvrir 10 centres d'abord, puis 20 dans un second temps. Passer de 10 à 20 n'ajoute que 5 points de couverture : c'est surtout un choix pour être plus juste entre les territoires. Les 2 bâtiments solides (Ouezzane Rouida, Teroual) peuvent être lancés tout de suite ; les 8 autres doivent d'abord être visités. Et pour les habitants trop loin, il faut prévoir des unités mobiles.
