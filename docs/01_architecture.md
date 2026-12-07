# 1. Architecture technique et reproductibilité

[← Retour au README](../README.md)

## 1.1 Une chaîne de modules indépendants

Le pipeline est une suite de modules Python. Chacun se lance avec `python -m src.<module>` et le `Makefile` les enchaîne.

Règle de base : **un module lit des fichiers, écrit des fichiers, et n'appelle jamais un autre module.** Cela donne trois garanties :

- un module peut être relancé seul ;
- une sortie peut être vérifiée avant de passer à l'étape suivante ;
- une erreur se trouve dans un fichier précis.

```
Mesurer                    Caractériser             Localiser            Restituer
table communale  ──►  IVNC 0–100  ──►  4 types + grappes LISA  ──►  MCLP / LSCP  ──►  site Tizi
(146 × 150)                                                         10 centres          6 pages
```

| Étape | Commande | Modules | Sorties principales |
|---|---|---|---|
| Collecte | `make data` | `collect` | `data/raw/` |
| Indicateurs | `make features` | `referential`, `population`, `census`, `connectivity`, `accessibility`, `supplements` | six tables communales |
| Harmonisation | (dans `make features`) | `harmonize` | `communes_features.csv` / `.gpkg` |
| Analyse | `make analysis` | `index`, `validate_ivnc`, `clustering`, `spatial`, `optimize`, `optimize_figures` | `ivnc_results.csv`, `typology.csv`, `hotspots.csv`, `lscp_results.csv`… |
| Figures | (dans les modules) | `maps`, `optimize_figures`, `pmedian` | 22 figures PNG, 200 dpi |
| Export du site | `make web-data` | `export_web` | `web/public/data/*.json` |

Taille du code : 21 modules, environ 8 400 lignes de Python, 17 fichiers de tests, 5 notebooks.

Les **notebooks** (`notebooks/01` à `05`) suivent les mêmes étapes, mais ils servent seulement à explorer et à vérifier. Les chiffres du rapport viennent des fichiers produits par les modules, jamais d'une cellule lancée à la main.

## 1.2 Cinq règles de méthode

1. **Une colonne, une source.** Une colonne de la table finale vient d'une seule couche. Si deux couches donnent le même nom de colonne, le calcul s'arrête.
2. **Un vide reste un vide.** Une valeur manquante n'est jamais remplacée par zéro (voir [02_donnees.md](02_donnees.md#24-les-valeurs-manquantes--trois-cas-jamais-zéro)).
3. **Rien n'est saisi à la main.** Tous les chiffres du site, des figures et du rapport viennent de fichiers exportés.
4. **Tout est reproductible.** Versions figées dans `environment.yml`, Docker comme seul environnement, graines aléatoires fixées à 42.
5. **Toute affirmation a un test.** 253 tests Python passés (4 ignorés) et 15 tests côté site.

## 1.3 Environnement

L'image Docker est construite depuis `environment.yml` (conda-forge, Python 3.11 : geopandas, libpysal, esda, scikit-learn, PuLP + CBC…). Trois services utilisent le dépôt monté dans `/app` :

| Service | Rôle | Adresse |
|---|---|---|
| `pipeline` | lancer les calculs | — |
| `jupyter` | explorer avec JupyterLab | http://localhost:8888 |
| `web` | servir le site (nginx) | http://localhost:8080 |

Commandes de référence :

```bash
docker compose build                              # une fois, ou après un changement de environment.yml
docker compose run --rm pipeline                  # tout : make data features analysis
docker compose run --rm pipeline make features    # une seule étape
docker compose run --rm pipeline python -m src.index      # un seul module
docker compose run --rm pipeline make web-data    # exporter les données du site
docker compose run --rm pipeline pytest           # tous les tests Python
docker compose up -d --build web                  # le site sur 127.0.0.1:8080
```

Sans Docker (conda) :

```bash
conda env create -n fracturenum-tta -f environment.yml
conda activate fracturenum-tta
make data && make features && make analysis && make web-data
```

La chaîne complète tourne en moins de vingt minutes sur une machine de référence.

**À savoir :**
- `pulp` de conda-forge a un chemin CBC relatif. Le `Dockerfile` le corrige avec un `sed` vers `/opt/conda/bin/cbc` : garder cette ligne si l'image de base change.
- L'image fixe `MPLBACKEND=Agg` : les figures matplotlib se font sans écran.
- `make features-cached` saute les couches dont la table existe déjà dans `data/processed/`.

## 1.4 Les tests

| Niveau | Nombre | Ce qui est vérifié |
|---|---|---|
| Unitaires | 200 | règles de fusion, normalisation, indicateurs, géométries |
| Intégration | 30 | cohérence de la table, typologie, spatial, optimisation |
| Export | 11 | fichiers JSON, arrondis, budget de taille, confidentialité |
| Site (Vitest) | 10 | simulateur, recherche, formats, cas limites |
| Parcours (Playwright) | 5 | six pages, curseur, recherche, liste des 146 communes |

Deux tests protègent des erreurs invisibles :
- aucune colonne ne contient un zéro à la place d'un vide urbain ;
- l'export du site ne lit jamais les fichiers bruts du datathon ni les coordonnées de douars (`tests/test_export_web.py`).

## 1.5 Données sensibles

Les organisateurs ont transmis des coordonnées de douars (`XY_Douars_*`). Elles sont **strictement confidentielles** :
- elles ne sont ni versionnées, ni publiées, ni cartographiées point par point ;
- seuls des agrégats par commune (distances moyennes, parts de population) sortent de `src/validate_xy.py` ;
- ne jamais partager `data/raw/datathon-data/` ni `data/interim/xy_*`.

Sans ces fichiers privés, `make features` garde la table déjà calculée `supplements_communes.csv`.
