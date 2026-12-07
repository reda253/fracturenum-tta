# 4. Les types de communes

[← Retour au README](../README.md)

Programme : `src/clustering.py`. Résultats : `data/processed/typology.csv` et `typology_profiles.csv`.

## 4.1 Pourquoi faire des types

Le score dit si une commune est très fragile ou pas. Mais il ne dit pas pourquoi.

Prenons deux communes qui ont toutes les deux 65. La première a un très mauvais réseau mais des habitants assez formés : il lui faut une antenne. La deuxième a un réseau correct mais beaucoup de gens qui ne savent pas lire : il lui faut un formateur. Même score, solution différente.

C'est pour ça qu'on a regroupé les communes qui se ressemblent en « types ».

## 4.2 Comment on a fait

On a pris les 4 notes de chaque commune (réseau, compétences, conditions de vie, isolement) et on a demandé à un algorithme de faire des groupes de communes qui ont des notes proches.

On a utilisé deux méthodes l'une après l'autre :
- la méthode de Ward fait un premier découpage, en rapprochant petit à petit les communes les plus semblables ;
- la méthode K-means améliore ce découpage, en déplaçant les communes vers le groupe qui leur ressemble le plus.

Les types sont numérotés du moins fragile (type 1) au plus fragile (type 4).

### Combien de types ?

Il fallait choisir le nombre de groupes. On a testé de 3 à 7. Deux mesures classiques (silhouette et Calinski–Harabasz) préféraient 3 groupes. On a quand même choisi 4, pour deux raisons :
- Avec 4, les groupes sont plus stables. Si on refait le calcul avec un peu moins de communes, on retrouve à peu près les mêmes groupes.
- Avec 3, on mélangeait les communes enclavées avec les communes qui manquent surtout de compétences. Ça faisait un gros groupe de 61 communes qui ont pourtant besoin de choses opposées (des unités mobiles pour les unes, de la formation pour les autres).

### Est-ce que les groupes sont stables ?

On a refait le découpage 500 fois en retirant à chaque fois des communes au hasard, puis on a regardé si chaque commune restait dans le même type. Si une commune change de type dans plus de 30 % des cas, on dit qu'elle est « transitoire » : elle est à la frontière entre deux types.

## 4.3 Les quatre types

Les notes vont de 0 (la commune la moins fragile de la région sur ce point) à 1 (la plus fragile).

| Type | Nom | Communes | Habitants | Score moyen | Réseau | Compétences | Conditions de vie | Isolement |
|---|---|---|---|---|---|---|---|---|
| 1 | Urbain connecté | 20 | 2 617 598 (65 %) | 27 | 0,45 | 0,26 | 0,26 | 0,11 |
| 2 | Rural moyennement équipé | 39 | 533 192 (13 %) | 48 | 0,62 | 0,53 | 0,52 | 0,25 |
| 3 | Rural sous-équipé, compétences fragiles | 53 | 461 811 (11,5 %) | 63 | 0,76 | 0,72 | 0,67 | 0,36 |
| 4 | Enclavé et sous-équipé | 34 | 417 621 (10 %) | 67 | 0,78 | 0,61 | 0,68 | 0,62 |

Le type 1, ce sont les grandes villes et leurs environs : Tanger, Tétouan, Larache, Ksar El Kebir, Martil, M'diq… Tout va plutôt bien. Il faut surtout entretenir ce qui existe et développer les services en ligne.

Le type 2, ce sont les plaines et les collines : le Loukkos, les environs de Tétouan et de Tanger, Fahs-Anjra. Ça va moyennement. Un meilleur réseau et un peu d'accompagnement devraient suffire.

Le type 3 se trouve surtout à Al Hoceïma, Larache et Ouezzane. C'est là que le niveau de compétences est le plus faible (0,72). Ajouter du réseau ne suffira pas : il faut surtout former les gens et les accompagner.

Le type 4, c'est le cœur du Rif (15 communes à Chefchaouen, 13 à Al Hoceïma). Le gros problème, c'est l'isolement : 0,62, contre 0,11 pour les villes. Les gens sont loin de tout. Il faut aller vers eux, avec des unités mobiles et des centres de proximité.

Une chose nous a frappés : les types 3 et 4 regroupent 87 communes, toutes rurales, mais seulement 22 % des habitants. Les personnes en difficulté sont peu nombreuses et éparpillées sur un grand territoire, ce qui rend le problème plus compliqué qu'il n'y paraît.

![Page Types de communes](images/03_types.png)

Répartition par province :

| Type | Al Hoceïma | Chefchaouen | Fahs-Anjra | Larache | M'diq-Fnideq | Ouezzane | Tanger-Assilah | Tétouan |
|---|---|---|---|---|---|---|---|---|
| 1 | 4 | 1 | 2 | 2 | 3 | 1 | 5 | 2 |
| 2 | 5 | 5 | 5 | 4 | 1 | 2 | 6 | 11 |
| 3 | 14 | 7 | 0 | 13 | 1 | 10 | 1 | 7 |
| 4 | 13 | 15 | 0 | 0 | 0 | 4 | 0 | 2 |

## 4.4 Les communes entre deux types

26 communes sur 146 sont « transitoires ». La plupart sont dans les types du milieu :

| Type | Communes transitoires | Ce que ça veut dire |
|---|---|---|
| 1 | 2 | frontière nette |
| 2 | 8 | frontière floue |
| 3 | 14 | frontière la plus floue |
| 4 | 2 | frontière nette |

Les moins stables sont Hjar Ennhal, Ksar El Majaz, Zarkt, Lamjaara et Arbaa Taourirt.

En pratique : on peut se fier au type pour les communes très favorisées (type 1) et très isolées (type 4). Pour les 26 communes transitoires, mieux vaut faire un diagnostic sur place avant de décider.

## 4.5 Ce qu'il faudrait faire pour chaque type

| Type | Priorité | Action principale | Quand |
|---|---|---|---|
| 1 | entretenir | services en ligne, accompagnement | en continu |
| 2 | renforcer | réseau et maison de services | bientôt |
| 3 | équiper et former | médiateurs numériques, formation | à moyen terme |
| 4 | désenclaver | unités mobiles, centres de proximité | en premier |

## 4.6 Limites

- Les communes ont des tailles très différentes : Tanger est petite et très peuplée, une commune de montagne peut être immense avec peu d'habitants. Les résultats dépendent de ce découpage.
- Les types du milieu (2 et 3) ne sont pas très stables. Ce sont des tendances plus que des étiquettes.
- Les types viennent du score, donc ils reprennent ses choix (comme les 25 % par axe).
- On n'a aucune donnée sur ce que les gens font vraiment sur Internet. Les types décrivent les conditions d'accès, pas les usages.
