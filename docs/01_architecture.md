# 1. Comment le projet est organisé

[← Retour au README](../README.md)

## 1.1 L'idée générale

Le projet, c'est une suite d'étapes. Chaque étape est un petit programme Python (on dit un « module ») qui prend des fichiers en entrée et produit d'autres fichiers en sortie.

Une règle simple : un module ne fait jamais appel à un autre module. Il lit les fichiers que l'étape d'avant a laissés, et c'est tout.

Pourquoi on a fait ça ? Parce que si une étape plante, on sait tout de suite où chercher. Et on peut relancer une seule étape sans tout refaire. Par exemple, si on change le calcul du score, on relance juste le score, pas toute la collecte des données.

```
Données brutes  ──►  Tableau des 146 communes  ──►  Score  ──►  Types et blocs  ──►  Centres  ──►  Site web
```

Voici les étapes et la commande qui lance chacune :

| Étape | Ce qu'elle fait | Commande |
|---|---|---|
| Collecte | télécharge les données (recensement, OpenStreetMap, Ookla…) | `make data` |
| Indicateurs | calcule, pour chaque commune, les chiffres dont on a besoin, puis les rassemble dans un seul tableau | `make features` |
| Analyses | calcule le score, les types de communes, les blocs, et choisit les centres | `make analysis` |
| Site | transforme les résultats en petits fichiers que le site peut lire | `make web-data` |

Au total : 21 modules Python, 17 fichiers de tests, et 5 notebooks.

Les notebooks (`notebooks/01` à `05`) nous ont servi à explorer et à vérifier les données. Mais les chiffres du rapport viennent toujours des modules, jamais d'un calcul fait à la main dans un notebook.

## 1.2 Les règles qu'on s'est fixées

1. Une colonne vient d'une seule source. Si deux sources donnent une colonne avec le même nom, le programme s'arrête au lieu d'en choisir une au hasard.
2. Une case vide reste vide. On ne met jamais un zéro à la place, parce que « pas de donnée » et « zéro » ne veulent pas dire la même chose (voir la page [Données](02_donnees.md)).
3. Personne ne tape de chiffre à la main. Tout ce qu'on voit sur le site et dans le rapport sort d'un fichier calculé.
4. Tout le monde doit pouvoir refaire les calculs et obtenir les mêmes résultats. Pour ça, les versions des logiciels sont figées, et les calculs qui utilisent du hasard partent toujours du même point de départ (la « graine » 42).
5. Ce qu'on affirme, on le vérifie avec un test automatique. Il y a 253 tests côté Python et 15 côté site.

## 1.3 L'environnement : Docker

Pour éviter le classique « ça marche sur mon PC mais pas sur le tien », tout tourne dans Docker. Docker crée une sorte de petit ordinateur virtuel où tous les logiciels sont déjà installés, avec exactement les bonnes versions (la liste est dans `environment.yml`).

Il y a trois services :

| Service | À quoi il sert | Adresse |
|---|---|---|
| `pipeline` | lancer les calculs | (pas d'adresse) |
| `jupyter` | ouvrir les notebooks | http://localhost:8888 |
| `web` | voir le site | http://localhost:8080 |

Les commandes utiles :

```bash
docker compose build                              # une fois au début, ou si environment.yml change
docker compose run --rm pipeline                  # tout recalculer
docker compose run --rm pipeline make features    # refaire une seule étape
docker compose run --rm pipeline python -m src.index      # relancer un seul module
docker compose run --rm pipeline make web-data    # mettre à jour les données du site
docker compose run --rm pipeline pytest           # lancer tous les tests Python
docker compose up -d --build web                  # lancer le site sur http://localhost:8080
```

Si vous préférez ne pas utiliser Docker, conda marche aussi :

```bash
conda env create -n fracturenum-tta -f environment.yml
conda activate fracturenum-tta
make data && make features && make analysis && make web-data
```

Tout recalculer prend moins de 20 minutes.

Quelques pièges qu'on a rencontrés :
- Le solveur d'optimisation (CBC) n'était pas trouvé dans Docker. Une ligne du `Dockerfile` corrige son chemin : il ne faut pas la supprimer.
- Les graphiques sont dessinés sans écran (`MPLBACKEND=Agg`), parce que Docker n'a pas d'affichage.
- `make features-cached` saute les étapes dont le résultat existe déjà, ce qui fait gagner du temps.

## 1.4 Les tests

Un test, c'est un petit programme qui vérifie automatiquement qu'une chose est vraie. Par exemple : « le tableau final a bien 146 lignes ».

| Type de test | Combien | Ce qu'ils vérifient (exemples) |
|---|---|---|
| Petits tests | 200 | une règle de calcul, une normalisation, une forme géographique |
| Tests d'ensemble | 30 | que le tableau, les types, les blocs et les centres sont cohérents |
| Tests de l'export | 11 | les fichiers du site, les arrondis, la confidentialité |
| Tests du site (Vitest) | 10 | le simulateur, la recherche d'une commune |
| Tests dans le navigateur (Playwright) | 5 | que les 6 pages s'ouvrent et réagissent |

Deux tests nous tiennent particulièrement à cœur, parce qu'ils attrapent des erreurs qu'on ne verrait pas à l'œil :
- un test vérifie qu'aucune ville n'a un zéro là où il devrait y avoir une case vide ;
- un autre (`tests/test_export_web.py`) vérifie que le site n'utilise jamais les données confidentielles des douars.

## 1.5 Les données confidentielles

Les organisateurs nous ont donné les coordonnées GPS des douars (`XY_Douars_*`). Ces données sont strictement confidentielles. Concrètement :
- elles ne sont pas sur GitHub, ni sur le site, ni sur aucune carte ;
- on les utilise seulement pour calculer des moyennes par commune (par exemple la distance moyenne à la route), et seules ces moyennes sortent du programme `src/validate_xy.py` ;
- il ne faut jamais partager le dossier `data/raw/datathon-data/` ni les fichiers `data/interim/xy_*`.

Si vous n'avez pas ces fichiers, ce n'est pas grave : `make features` réutilise le tableau déjà calculé `supplements_communes.csv`.
