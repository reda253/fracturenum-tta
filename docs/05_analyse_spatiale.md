# 5. Où la fragilité se concentre sur la carte

[← Retour au README](../README.md)

Programmes : `src/spatial.py` et `src/maps.py`. Résultats : `data/processed/hotspots.csv`.

## 5.1 La question

Les communes fragiles sont-elles éparpillées un peu partout, ou bien collées les unes aux autres ? La réponse change tout. Si elles sont regroupées, on peut faire un seul grand programme pour tout le groupe, au lieu de 10 petits projets séparés.

## 5.2 Les communes fragiles sont-elles groupées ?

Pour le savoir, on utilise un test qui s'appelle l'indice de Moran. L'idée est simple : on regarde si une commune a un score proche de celui de ses voisines.
- Si le résultat est proche de 0, les scores sont répartis au hasard sur la carte.
- Plus il est proche de 1, plus les communes voisines se ressemblent.

Deux communes sont « voisines » si elles se touchent, même par un coin. En moyenne, une commune a 5 voisines.

Résultat : 0,51. C'est élevé. Une commune fragile a presque toujours des voisines fragiles. Pour être sûrs que ce n'est pas un hasard, on a mélangé les scores au hasard 9 999 fois : jamais on n'a obtenu un résultat aussi fort (p = 0,0001).

On a fait le même test sur chaque partie du score :

| Partie du score | Moran | Est-ce groupé ? |
|---|---|---|
| Score global | 0,51 | oui, nettement |
| Réseau | 0,46 | oui |
| Compétences | 0,42 | oui |
| Conditions de vie | 0,33 | le moins groupé : aucun bloc ne ressort |
| Isolement | 0,67 | le plus groupé |
| Usage d'Internet estimé | 0,64 | oui |
| Écart femmes / hommes (lecture) | 0,62 | oui |

Ce qu'on en tire :
- L'isolement est le plus regroupé. Ça se comprend : les montagnes du Rif forment un seul grand bloc.
- Les conditions de vie (pauvreté) ne forment aucun bloc. La pauvreté est présente un peu partout, dans chaque commune. Ça relève plutôt d'une aide sociale aux familles que d'un programme ciblé sur certaines communes.
- Les compétences se regroupent ailleurs que le réseau, surtout à Larache et Al Hoceïma. Il faut donc traiter ces deux problèmes séparément.

## 5.3 Trouver les blocs de communes

Le test de Moran dit si les communes sont groupées en général. Pour savoir où sont les groupes, on utilise un deuxième test, appelé LISA. Il classe chaque commune dans une de ces cases :

| Case | Ce que ça veut dire | Communes trouvées |
|---|---|---|
| HH (haut-haut) | commune fragile entourée de communes fragiles | 11 |
| LL (bas-bas) | commune favorisée entourée de communes favorisées | 8 |
| HL | commune fragile au milieu de communes favorisées | 0 |
| LH | commune favorisée au milieu de communes fragiles | 0 |

Un détail important : quand on fait 146 tests à la fois, quelques communes vont sortir « par hasard ». Environ 7 sur 146, rien que par chance. Pour éviter ça, on a utilisé une correction (Benjamini–Hochberg) qui rend le test plus sévère. Après correction, il reste 19 communes vraiment significatives.

## 5.4 Le bloc des 11 communes du Rif

Les 11 communes HH ont 142 381 habitants (3,5 % de la région) et un score moyen de 69. Dix d'entre elles se touchent et forment un seul bloc :

Abdelghaya Souahel, Bni Ahmed Imoukzan, Bni Bouchibet, Bni Bounsar, Bni Rzine, Issaguen, Ketama, Ouaouzgane, Taghzout, Tamorot.

La onzième, Sidi Bouzineb, est un peu à l'écart. Huit sont dans la province d'Al Hoceïma, trois dans celle de Chefchaouen. Presque toutes (10 sur 11) sont aussi du type 4, « enclavé ». Deux méthodes différentes montrent donc le même endroit.

Les 8 communes LL forment deux petits groupes sur la côte : Tanger, Gueznaia, Laaouama, Al Bahraoyine et Ksar Sghir d'un côté ; M'diq, Martil et Mallalienne de l'autre.

![Page Zones prioritaires](images/04_zones.png)

On a vérifié le résultat de deux façons :
- Avec un autre test (Getis–Ord), les 11 communes ressortent aussi toutes comme des « points chauds ».
- En changeant la définition de « voisin » (les 6 communes les plus proches au lieu de celles qui se touchent), 18 communes changent de case, mais aucune ne passe de « fragile » à « favorisée ». L'endroit du bloc est donc solide ; ses bords exacts peuvent bouger un peu.

Une déception, qu'on a gardée dans le rapport : on espérait trouver des communes LH, c'est-à-dire des communes favorisées au milieu de communes fragiles. Elles auraient été parfaites pour y installer un centre qui serve tout le voisinage. Il n'y en a aucune. C'est pour ça que l'emplacement des centres a été calculé autrement, par optimisation (voir [06_centres_proximite.md](06_centres_proximite.md)).

## 5.5 Croiser avec l'usage d'Internet

On a aussi regardé ensemble le score d'une commune et l'usage d'Internet de ses voisines :
- 16 communes sont fragiles et entourées de voisines qui utilisent peu Internet (14 à Ouezzane, 2 à Larache). Elles cumulent les deux problèmes : c'est par elles qu'il faudrait commencer l'accompagnement.
- 15 communes, au contraire, sont sur la côte déjà connectée (Tanger, Assilah, Martil, M'diq).

Ce résultat est à prendre avec prudence, parce que l'usage d'Internet par commune est estimé, pas mesuré.

## 5.6 Les cartes

Toutes les cartes du projet sont faites par le même programme (`src/maps.py`), pour qu'elles se ressemblent et qu'on puisse les comparer :
- une palette orange en 5 niveaux, du plus clair (peu fragile) au plus foncé (très fragile) ;
- rouge pour les blocs fragiles, bleu pour les blocs favorisés, gris pour le reste ;
- les frontières des provinces, une flèche du nord, une échelle et la source.

Le site utilise les mêmes couleurs : une commune a la même couleur partout.

## 5.7 Limites

- Une immense commune de montagne compte autant qu'un petit quartier de ville. Les résultats dépendent du découpage des communes.
- Avec seulement 999 mélanges au hasard, aucune commune n'aurait pu passer le test corrigé. On a donc fait 9 999 mélanges.
- Notre définition de « voisin » (se toucher) ignore les montagnes et les rivières, qui peuvent séparer deux communes voisines.
- Le niveau de la commune cache ce qui se passe à l'intérieur : deux douars d'une même commune peuvent être à des heures l'un de l'autre. C'est pour ça que le choix des centres travaille sur 3 434 groupes d'habitations, pas sur les 146 communes.
