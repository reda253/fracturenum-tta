# Tizi — la fracture numérique au nord du Maroc

*Tizi* veut dire « col » en amazigh : le passage entre deux montagnes.

Projet FractureNum TTA, pour le Datathon Data-Territoires 2026 (HCP, Direction régionale Tanger-Tétouan-Al Hoceïma). Pour les 146 communes de la région, le projet :
- calcule un **score de fragilité numérique** (IVNC, de 0 à 100) ;
- classe les communes en **4 types** ;
- repère les **blocs de communes fragiles** voisines ;
- propose **où ouvrir des centres de proximité numériques** pour toucher le plus d'habitants.

Les résultats sont présentés sur un **site web** (carte 3D, simulateur de centres) et dans le rapport.

---

## Voir le site en 2 minutes (Docker)

Il faut seulement [Docker Desktop](https://www.docker.com/products/docker-desktop/), Git et un accès au dépôt (il est privé). Ni Python ni Node ne sont nécessaires.

```bash
git clone https://github.com/reda253/fracturenum-tta.git
cd fracturenum-tta
docker compose up -d --build web
```

Ouvrir **http://localhost:8080**. Pour arrêter : `docker compose stop web`.

L'image `tizi-web` contient :
- le site, compilé ;
- les données qu'il affiche (`web/public/data/`, déjà dans le dépôt) ;
- les 5 notebooks, convertis en pages HTML pendant la construction (page « Méthode et données »).

**Sous Windows,** si `docker compose build` échoue avec `additional privileges requested: ... fs.read`, construire l'image à la main puis la lancer :

```bash
docker build -f web/Dockerfile -t tizi-web:latest .
docker compose up -d --no-build web
```

**Si la carte reste vide** après une mise à jour, recharger la page sans le cache (Ctrl + F5).

### Les pages du site

| Page | Adresse | Ce qu'elle montre |
|---|---|---|
| Accueil | `/` | La carte des 146 communes, les chiffres clés, les 10 communes les plus fragiles |
| Ma commune | `/commune` | La fiche d'une commune : score, points faibles, évolution 2014 → 2024 |
| Types de communes | `/profils` | Les 4 types de communes et ce qu'il faudrait pour chacun |
| Zones prioritaires | `/zones` | Le bloc de 11 communes fragiles du Rif |
| Centres de proximité | `/simulateur` | Combien d'habitants on atteint avec N centres, comparé à des règles simples |
| Méthode et données | `/methode` | Sources, calcul du score, vérifications, limites, notebooks |

Le site marche aussi sans Internet : si le relief 3D ne charge pas, une image de relief incluse prend le relais.

---

## Refaire les analyses (pipeline Python)

Tout tourne dans l'image `fracturenum-tta` (Python 3.11, environnement conda figé dans `environment.yml`).

```bash
docker compose build app                             # image fracturenum-tta (partagée par pipeline et jupyter)
docker compose run --rm pipeline                     # tout : make data features analysis
docker compose run --rm pipeline make features       # une seule étape
docker compose run --rm pipeline pytest              # les tests Python
```

Les étapes, dans l'ordre :

| Étape | Commande | Modules |
|---|---|---|
| Collecte | `make data` | `collect` |
| Indicateurs par commune | `make features` | `referential`, `population`, `census`, `connectivity`, `accessibility`, `supplements`, `harmonize` |
| Analyses | `make analysis` | `index` (score), `clustering` (types), `spatial` (blocs), `optimize` (centres) |
| Données du site | `make web-data` | `export_web` : `data/processed/` → `web/public/data/*.json` |
| Notebooks en HTML | `make web-notebooks` | `jupyter nbconvert` → `web/public/notebooks/` |
| Relief hors ligne | `python -m src.export_web --hillshade` | image `web/public/hillshade_tta.png` (il faut les tuiles DEM de `make data`) |

Après une analyse modifiée, lancer `make web-data`, puis reconstruire le site : `docker compose up -d --build web`.

JupyterLab, pour explorer : `docker compose up jupyter`, puis http://localhost:8888.

Sans Docker (conda) :

```bash
conda env create -n fracturenum-tta -f environment.yml && conda activate fracturenum-tta
make data && make features && make analysis && make web-data
```

---

## Développer le site (Node 20+)

```bash
cd web
npm ci
npm run dev          # http://localhost:5173, rechargement à chaque modification
npm test             # tests unitaires (Vitest)
npm run e2e          # tests dans le navigateur (Playwright, utilise Chrome installé)
E2E_URL=http://localhost:8080 npm run e2e   # les mêmes tests sur l'image Docker
npm run build && npm run preview            # version finale, sur http://localhost:4173
```

- **Sous Windows,** lancer `npm test` depuis un chemin qui commence par `C:\` (C majuscule). Avec `c:\`, Vitest se charge deux fois et tous les tests échouent avec une erreur sur `config`.
- **Textes du site :** tout le texte affiché est dans `web/src/copy.fr.ts`, en français simple.
- **Documents de conception :**
  - Design, couleurs et animations : [docs/DESIGN.md](docs/DESIGN.md)
  - Plan de construction et suivi : [docs/plan_website.md](docs/plan_website.md)

---

## Organisation du dépôt

```
src/            modules Python du pipeline (un module = une étape, lancé avec python -m src.<module>)
tests/          tests Python (pytest)
notebooks/      exploration, une étape par notebook (01 à 05)
data/raw/       sources téléchargées (non versionnées)
data/interim/   extraits intermédiaires
data/processed/ tables finales des 146 communes, résultats des analyses
data/crosswalks/ correspondances de noms faites à la main
web/            le site Tizi (React, MapLibre) et son Dockerfile
docs/           plans de travail et design
```

`data/sources.md` décrit chaque source : adresse, accès et contenu.

## Données confidentielles

Les fichiers envoyés par les organisateurs (`data/raw/datathon-data/`) sont privés et ne sont pas dans le dépôt. Sans eux, `make features` garde la table déjà calculée `supplements_communes.csv`.

Les coordonnées des douars (`XY_Douars_*`) sont **strictement confidentielles** :
- ne jamais les partager, les publier ni les afficher sur une carte ;
- ne jamais partager `data/interim/xy_*`.

Le site n'utilise aucune de ces données, et un test le vérifie (`tests/test_export_web.py`).

## Équipe

| Membre | Rôle |
|---|---|
| Reda | Données, export du site |
| Alae | Score de fragilité |
| Oubay | Types de communes, blocs, cartes |
| Omar | Placement des centres |
