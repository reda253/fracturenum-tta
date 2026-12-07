# 2. Les données

[← Retour au README](../README.md)

La liste complète des sources (adresse, comment y accéder, ce qu'elles contiennent) est dans [`data/sources.md`](../data/sources.md). Ce que veut dire chaque colonne est expliqué dans [`data/dictionary.csv`](../data/dictionary.csv).

## 2.1 D'où viennent les données

On a utilisé six types de sources. Le but est d'avoir, pour chaque commune, une seule ligne avec tous ses chiffres.

| Ce qu'on cherche | Source | Programme |
|---|---|---|
| La liste officielle des communes et leurs frontières | recensement HCP 2024 + OpenStreetMap | `referential` |
| Où vivent les gens, le relief | WorldPop (carrés de 100 m), modèle de terrain Copernicus | `population` |
| Éducation, logement, emploi | recensement HCP 2024 | `census` |
| Temps de trajet vers les services | routes et services publics d'OpenStreetMap | `accessibility` |
| Vitesse d'Internet | tests de débit Ookla | `connectivity` |
| Pauvreté (pour vérifier) | fichiers donnés par les organisateurs | `supplements` |

Trois choses à savoir sur ces sources :
- Ookla, ce sont des tests de vitesse que les gens font eux-mêmes sur leur téléphone. Si personne n'a fait de test dans un coin, on n'a pas de mesure. Ça ne veut pas dire qu'il n'y a pas de réseau.
- WorldPop dit combien de personnes vivent dans chaque carré de 100 m. On ajuste ces chiffres pour que le total de chaque commune soit égal au recensement.
- OpenStreetMap est une carte faite par des bénévoles. Elle est bien remplie sur la côte, beaucoup moins dans le Rif. Certaines écoles ou dispensaires de montagne n'y sont tout simplement pas.

## 2.2 Relier les communes entre elles

Problème : les frontières des communes viennent d'OpenStreetMap, mais OpenStreetMap n'a pas le code officiel HCP des communes. Il faut donc relier les deux par le nom.

Ce n'est pas si simple, parce qu'un même nom peut s'écrire de plusieurs façons. Par exemple « Bni Ahmed » et « Beni Ahmed ». On enlève donc les accents et les petits mots, puis un outil (`rapidfuzz`) cherche le nom le plus proche dans la même province.

Résultat : 140 communes sont reliées automatiquement. Pour les 6 restantes, on les a reliées à la main en vérifiant sur une carte (Sebt Azzinate, Ain Lahsan, Souk L'qolla, Sahel, Rissana Chamalia, Rissana Janoubia). Ces correspondances sont dans `data/crosswalks/`.

Le fichier obtenu, `communes_ref.gpkg`, est la référence pour tout le projet : code, nom, province, rural ou urbain, population, frontières.

Pour les frontières, on a pris l'extrait OpenStreetMap de Geofabrik. On n'a pas pris GADM, une autre source connue, parce qu'elle date d'avant le découpage actuel et qu'il lui manque les provinces d'Ouezzane et de M'diq-Fnideq.

## 2.3 Rassembler tout dans un seul tableau

Le programme `harmonize` colle toutes les sources ensemble, commune par commune, en utilisant le code de la commune. Ce code est gardé comme du texte et pas comme un nombre, parce que certains codes commencent par un zéro (et un nombre perdrait ce zéro).

Il suit trois règles :
1. Chaque source doit avoir exactement les 146 communes, ni plus, ni moins, sans doublon.
2. Si deux sources donnent une colonne avec le même nom, c'est une erreur, et le programme s'arrête.
3. Le programme ne modifie pas les valeurs. Les minutes restent des minutes, les Mbit/s restent des Mbit/s. C'est le score qui fera ses calculs plus tard.

À la fin, on a un tableau de 146 lignes (une par commune) et 150 colonnes, pour 4 030 222 habitants : 129 communes rurales et 17 urbaines.

## 2.4 Les cases vides

Une case vide ne veut pas toujours dire la même chose. On a trois cas :

| Cas | Exemple | Combien de communes | Ce qu'on fait |
|---|---|---|---|
| La question ne se pose pas | la distance à la route goudronnée pour une ville | les 17 villes | on laisse vide ; ces indicateurs ne comptent que pour les 129 communes rurales |
| Il n'y a rien à mesurer | le débit d'Internet fixe, là où personne n'a d'Internet fixe testé | 16 | on laisse vide, et le score lit ça comme « pas d'accès fixe » |
| Il manque juste une mesure | le débit mobile d'une commune sans aucun test | 1 | on laisse vide, et on calcule avec les autres indicateurs |

Pourquoi ne pas mettre zéro ? Prenons la distance à la route goudronnée. Si on mettait 0 km pour les 17 villes, elles auraient la meilleure note possible sur un indicateur qui ne les concerne même pas. Ça fausserait le score.

## 2.5 Les étiquettes de qualité

Certains chiffres sont plus fiables que d'autres. Pour le dire, chaque indicateur important a une étiquette :
- `observed` : mesuré ;
- `estimated` : estimé ;
- `low_sample` : mesuré, mais sur très peu de tests (moins de 30 tests ou moins de 10 téléphones) ;
- `missing` : manquant.

Dans le score, un chiffre `low_sample` compte deux fois moins qu'un chiffre normal. C'est le cas du débit mobile dans 72 communes, et du débit fixe dans 60. Sur le site, chaque chiffre affiche aussi son étiquette, pour que le lecteur sache s'il peut lui faire confiance.

## 2.6 Les vérifications automatiques

Avant d'enregistrer le tableau, le programme vérifie plusieurs choses. S'il y a un problème, il s'arrête.

| On vérifie que… |
|---|
| il y a bien 146 communes, sans doublon |
| la population totale fait 4 030 222, et le total de chaque province correspond au recensement |
| les pourcentages sont tous entre 0 et 100 |
| aucun temps, débit ou distance n'est négatif |
| là où il y a plus d'analphabétisme, l'usage d'Internet estimé est plus faible (c'est bien le cas : corrélation de −0,74) |
| chaque chiffre a une étiquette de qualité valide |
| chaque colonne est expliquée dans `data/dictionary.csv` |

Le fichier `data/dictionary.csv` dit aussi, pour chaque colonne, si une valeur haute est une bonne ou une mauvaise nouvelle. Par exemple, un débit élevé c'est bien, un temps de trajet élevé c'est mal. Le score lit cette information dans ce fichier.

## 2.7 Estimer l'usage d'Internet par commune

C'est la grosse difficulté du projet : personne ne publie l'usage d'Internet par commune. Le HCP le donne seulement par province, et par âge, niveau d'études, sexe et milieu (rural ou urbain).

Alors on l'a estimé. L'idée : si on sait que, dans la région, 80 % des jeunes diplômés en ville utilisent Internet, et qu'une commune a beaucoup de jeunes diplômés, elle aura probablement un usage élevé. On fait ce calcul pour chaque commune, puis on ajuste pour que le total de chaque province corresponde au chiffre du HCP.

Pour vérifier, on a caché une province à la fois et on a comparé notre estimation au vrai chiffre :

| Ce qu'on estime | Erreur moyenne | Pire erreur |
|---|---|---|
| Usage d'Internet | 6,6 points | 15,3 points (Ouezzane) |
| Avoir un téléphone mobile | 3,1 points | 5,8 points (Chefchaouen) |
| Avoir un ordinateur | 1,5 point | 2,4 points (Tanger-Assilah) |

Ces estimations ne servent qu'à vérifier le score. Elles ne sont jamais utilisées pour le calculer.

## 2.8 Limites

- Les données décrivent 2024. Seules la pauvreté et le manque de moyens de communication existent aussi pour 2014. On ne peut donc pas vraiment suivre l'évolution.
- Ookla mesure les gens qui testent leur connexion, pas la couverture réelle du réseau.
- OpenStreetMap manque beaucoup de choses dans le Rif rural. Par exemple, pour l'école primaire, les distances calculées avec OpenStreetMap ne ressemblent presque pas à celles du HCP (corrélation de 0,07).
- L'usage d'Internet estimé utilise en partie les mêmes chiffres que le score (âge, études). Ce n'est donc pas une vérification complètement indépendante.
