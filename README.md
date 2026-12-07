# Tizi : la fracture numérique au nord du Maroc

*Tizi* veut dire « col » en amazigh : le passage entre deux montagnes.

Projet FractureNum TTA, présenté au Datathon Data-Territoires 2026 du Haut-Commissariat au Plan (Direction régionale Tanger-Tétouan-Al Hoceïma).

> La question posée : dans les 146 communes de Tanger-Tétouan-Al Hoceïma, où la fracture numérique est-elle la plus forte, et où faut-il ouvrir en priorité des centres de proximité numériques ?

| | |
|---|---|
| Site en ligne | https://digitalscore.lsi2.workers.dev |
| Rapport complet (PDF, 47 pages) | [report/rapport_fracturenum_tta_v1.pdf](report/rapport_fracturenum_tta_v1.pdf) |
| Documentation détaillée | [docs/](docs/) |
| Code source | ce dépôt (`src/`, `web/`, `notebooks/`) |

---

## Sommaire

1. [Équipe](#équipe)
2. [Livrables](#livrables)
3. [Résultats en bref](#résultats-en-bref)
4. [Couche métier](#couche-métier)
5. [Couche technique](#couche-technique)
6. [Sources de données](#sources-de-données)
7. [Le site Tizi, page par page](#le-site-tizi-page-par-page)
8. [Lancer le projet](#lancer-le-projet)
9. [Organisation du dépôt](#organisation-du-dépôt)
10. [Limites](#limites)
11. [Données confidentielles](#données-confidentielles)

---

## Équipe

| Membre | Rôle | Périmètre |
|---|---|---|
| Mohamed Reda EL ARROUD | Données et export | référentiel, couches, harmonisation, contrat de données du site |
| Alae BENMAOU | Indice | IVNC, Monte Carlo, PCA, validation externe |
| Oubay EL ARABI SERGHINI | Typologie et espace | Ward / K-means, LISA, cartographie |
| Omar AOUICHI | Optimisation | MCLP, LSCP, p-median, scénarios, sites |

Encadrant : Pr. M'hamed AIT KBIR

---

## Livrables

| Demandé | Où |
|---|---|
| Code source | ce dépôt : pipeline Python (`src/`), site web (`web/`), notebooks (`notebooks/`), tests (`tests/`, `web/e2e/`) |
| Méthodologie adoptée | [Couche technique](#couche-technique) ci-dessous, détails dans [docs/](docs/) |
| Sources de données exploitées | [Sources de données](#sources-de-données), détails dans [data/sources.md](data/sources.md) et [docs/02_donnees.md](docs/02_donnees.md) |
| Résultats obtenus | [Résultats en bref](#résultats-en-bref), [docs/08_recommandations.md](docs/08_recommandations.md) |
| Rapport | [report/rapport_fracturenum_tta_v1.pdf](report/rapport_fracturenum_tta_v1.pdf) |
| Prototype / tableau de bord / démonstration | le site Tizi : [en ligne](https://digitalscore.lsi2.workers.dev) ou en local avec Docker ([Lancer le projet](#lancer-le-projet)) |

---

## Résultats en bref

| Chiffre | Ce qu'il veut dire |
|---|---|
| 146 communes, 4,03 M habitants, 8 provinces | le territoire étudié |
| 21 indicateurs, 4 axes | ce qui compose le score de fragilité (IVNC) |
| 54,97 | score moyen sur 100 (de 14,24 à Martil à 80,51 à Chakrane) |
| 29 communes, 274 213 habitants | les communes les plus fragiles (dernier quintile), toutes rurales |
| 4 types de communes | urbain connecté, rural moyen, rural sous-équipé, enclavé |
| 0,509 (p = 0,0001) | indice de Moran : la fragilité se concentre en blocs |
| 11 communes, 142 381 habitants | le bloc fragile du Rif |
| 72,0 % de la population | à moins de 15 min d'un des 10 centres proposés |
| +278 600 habitants (+7,3 pts) | gagnés par rapport à la meilleure règle simple |
| 0,98 à 30 M MAD | coût d'ouverture des 10 centres (bâtiments existants équipés, ou bâtiments neufs) |
| 11,7 à 18 M MAD | économisés : une règle simple aurait besoin de 16 centres au lieu de 10 |
| −0,952 | corrélation entre le score et l'usage d'Internet observé par le HCP (8 provinces) |

---

## Couche métier 

La région est très inégale. D'un côté Tanger et Tétouan, sur la côte ; de l'autre un arrière-pays rifain où certaines communes sont à plusieurs heures du premier service public. 129 communes sur 146 sont rurales. L'usage d'Internet dépasse 68 % à Tanger-Assilah et tombe sous 40 % dans le Rif.

Le problème de départ, c'est qu'aucune source publique ne mesure l'usage d'Internet par commune. On a donc construit un score à partir des conditions d'accès (réseau, compétences, conditions de vie, enclavement), puis on l'a comparé aux quelques mesures qui existent, surtout au niveau des provinces.

Ce qu'on a trouvé :

1. Mesurer. Le score de fragilité (IVNC, de 0 à 100) est élevé surtout dans 29 communes rurales et dans un bloc de 11 communes voisines du Rif.
2. Caractériser. Les communes fragiles n'ont pas toutes le même problème. Dans 53 d'entre elles, c'est d'abord le niveau de compétences, et il faudrait de la formation. Dans 34 autres, c'est l'enclavement, et il faudrait des unités mobiles ou des centres. Installer une antenne 4G n'aidera pas beaucoup une commune où le vrai manque est un médiateur.
3. Localiser. Avec 10 bâtiments publics qui existent déjà (écoles, postes…), choisis par optimisation parmi 1 229, 72 % de la population se retrouve à moins de 15 minutes d'un centre.
4. Chiffrer. Équiper ces 10 bâtiments coûterait environ 1 million de dirhams, soit 35 centimes par habitant atteint ; s'il fallait construire, on monterait à 19,6 à 30 millions. Pour toucher autant de monde, la meilleure règle simple aurait besoin de 16 centres, donc 6 de plus (11,7 à 18 millions de dirhams en bâtiments neufs). Ces prix viennent de quatre projets publics réels au Maroc et ne comptent que l'ouverture, pas le fonctionnement de chaque année.

Nos recommandations :

1. Traiter les 11 communes du bloc rifain dans un seul programme plutôt qu'en 11 projets séparés.
2. Ouvrir 10 centres en première phase, dans les 8 provinces. Au-delà, chaque centre en plus apporte peu.
3. Lancer tout de suite les 2 sites qui restent choisis quel que soit le scénario (postes d'Ouezzane Rouida et de Teroual), et aller voir les 8 autres sur le terrain avant de décider.
4. Prévoir des unités mobiles pour les 1,07 M d'habitants qui restent à plus de 15 minutes.
5. Dans les 53 communes de type 3, mettre l'argent dans la médiation et la formation plutôt que dans le réseau.
6. Publier le score avec sa marge d'incertitude, et ne pas l'utiliser comme un classement au rang près.

Côté calendrier, on propose de confirmer les sites dans les 3 premiers mois, d'ouvrir les 10 centres et 2 unités mobiles entre 3 et 12 mois, puis de passer à 20 centres et de recalculer l'indice chaque année.

Le détail, avec les limites et la feuille de route complète, est dans [docs/08_recommandations.md](docs/08_recommandations.md).

---

## Couche technique

Le projet est une suite de modules Python qui va de la donnée brute jusqu'au site web. Chaque module lit des fichiers et en écrit d'autres, sans appeler les autres modules, ce qui permet de relancer une étape seule.

```
6 sources ──► table 146 × 150 ──► IVNC 0–100 ──► 4 types + blocs ──► 10 centres ──► site Tizi
              (harmonize)          (index)        (clustering,       (optimize)      (export_web
                                                   spatial)                           + React)
```

| Étape | En résumé | Détails |
|---|---|---|
| Architecture | modules `python -m src.<module>`, Docker, versions figées, graine 42, 253 tests Python + 15 tests site | [docs/01_architecture.md](docs/01_architecture.md) |
| Données | 6 familles de sources réunies dans une table de 146 communes × 150 colonnes, 52 drapeaux de qualité, 7 contrôles bloquants ; un vide n'est jamais remplacé par zéro ; usage d'Internet estimé par petite aire (pour vérifier seulement) | [docs/02_donnees.md](docs/02_donnees.md) |
| Indice IVNC | 21 indicateurs, 4 axes à poids égal ; orientation, log, winsorisation, min-max ; 10 000 simulations Monte Carlo ; variante PCA ; validation externe (−0,952 au niveau provincial) | [docs/03_indice_ivnc.md](docs/03_indice_ivnc.md) |
| Typologie | Ward + K-means sur les 4 axes standardisés ; k = 4 choisi pour la stabilité (bootstrap, 500 tirages) ; 26 communes « transitoires » signalées | [docs/04_typologie.md](docs/04_typologie.md) |
| Analyse spatiale | Moran global, LISA corrigé par Benjamini–Hochberg, contrôles Getis–Ord Gi* et KNN-6 ; un bloc HH de 11 communes | [docs/05_analyse_spatiale.md](docs/05_analyse_spatiale.md) |
| Centres de proximité | MCLP pondéré par la vulnérabilité, LSCP, p-median ; 3 434 grappes d'habitat, 1 229 bâtiments candidats ; résolution exacte (PuLP + CBC) ; comparaison à 3 règles simples et 1 000 tirages ; 16 scénarios de robustesse | [docs/06_centres_proximite.md](docs/06_centres_proximite.md) |
| Coût des centres | prix tirés de 4 projets publics publiés (`data/centre_costs.csv`) ; 2 scénarios (bâtiment neuf, bâtiment existant) ; coût total, coût par habitant et économie face aux règles simples, pour tout N (`src/costs.py` → `costs.json`). Ajouté après le rapport v1 | [docs/09_cout_des_centres.md](docs/09_cout_des_centres.md) |
| Site web | site statique React + MapLibre qui ne calcule rien : il lit 10 fichiers JSON (≈ 228 Ko) exportés par le pipeline | [docs/07_site_tizi.md](docs/07_site_tizi.md) |

Outils : Python 3.11 (geopandas, rapidfuzz, scikit-learn, libpysal, esda, PuLP + CBC), Docker, JupyterLab ; Vite, React 19, TypeScript, MapLibre GL, ECharts, Tailwind CSS 4 ; pytest, Vitest, Playwright ; Cloudflare Workers.

---

## Sources de données

| Source | Ce qu'elle apporte |
|---|---|
| HCP, RGPH 2024 | population, éducation, logement, emploi, par commune ; usage d'Internet par province |
| Fichiers du Datathon (HCP) | pauvreté et privation de communication 2014 / 2024 (pour vérifier le score) ; douars (confidentiel, agrégats seulement) |
| Ookla Open Data | débits mobile et fixe mesurés, 7 trimestres |
| OpenStreetMap (Geofabrik) | limites communales, routes, services publics, bâtiments candidats |
| WorldPop | où vivent les habitants, carrés de 100 m |
| Copernicus DEM 30 m, GHS-SMOD | relief, pente, degré d'urbanisation |

Adresses, accès et contenu de chaque source : [data/sources.md](data/sources.md). Sens de chaque colonne : [data/dictionary.csv](data/dictionary.csv).

---

## Le site Tizi, page par page

Chaque page répond à une seule question, et la couleur veut dire la même chose partout : plus l'orange est foncé, plus la commune est fragile.

### 1. Accueil : « Où en est la région ? »

![Accueil](docs/images/01_accueil.png)

La carte montre les 146 communes sur le relief, colorées selon leur score (5 niveaux, de « faible » à « très élevée »). Le Rif ressort tout de suite, plus foncé que la côte.

Les onglets en haut (Global, Réseau, Compétences, Conditions de vie, Isolement) changent le score affiché, pour regarder un axe à la fois. Le menu « Province » zoome sur une province.

En bas, on trouve les chiffres clés (29 communes très fragiles et 274 200 habitants, 39 points d'écart entre Chefchaouen et Tanger-Assilah, 5,6 points d'écart entre femmes et hommes sur Internet), la liste des 10 communes les plus fragiles (Chakrane, Taghzout, Tamsaout…) et les 4 types de communes avec leur population.

### 2. Ma commune : « Où en est ma commune ? »

![Ma commune](docs/images/02_ma_commune.png)

On cherche une commune par son nom, ou on clique dessus sur la carte. Sur la capture, c'est Tamorot (Chefchaouen).

La fiche donne le score (69/100) et le rang (20e commune la plus fragile sur 146), avec quelques étiquettes : niveau « Très élevée », type « Enclavé et sous-équipé », appartenance au bloc de communes fragiles, point faible « Isolement ». L'incertitude est dite en mots (« Parmi les 20 plus vulnérables dans 6 simulations sur 10 »), et une ligne dit ce qu'il faudrait faire, ici des unités mobiles et des centres de proximité.

À droite, « Pourquoi ce score ? » montre les 4 scores (Réseau 72, Compétences 53, Conditions de vie 68, Isolement 85) et leur moyenne. En cliquant sur une ligne, on voit les indicateurs derrière, avec leur fiabilité (observé, estimé ou faible échantillon). Le radar compare la commune à une commune typique, on peut la comparer à une autre commune, et plus bas il y a l'évolution entre 2014 et 2024.

### 3. Types de communes : « Fragile comment ? »

![Types de communes](docs/images/03_types.png)

Chaque carte présente un type, ses 4 scores et ce qu'il faudrait y faire :

| Type | Communes | Ce qu'il faudrait |
|---|---|---|
| Urbain connecté | 20 (2,6 M hab.) | maintenir l'infrastructure, développer les e-services |
| Rural moyennement équipé | 39 | renforcer la couverture et l'accompagnement |
| Rural sous-équipé, compétences fragiles | 53 | médiation numérique et formation |
| Enclavé et sous-équipé | 34 | unités mobiles et centres de proximité |

Sur la carte, chaque commune prend la couleur de son type. Le type 4, le plus foncé, couvre presque tout le centre du Rif.

### 4. Zones prioritaires : « Où la fragilité se concentre-t-elle ? »

![Zones prioritaires](docs/images/04_zones.png)

En rouge, le bloc de 11 communes voisines du Rif (142 400 habitants) : des communes fragiles entourées d'autres communes fragiles. Pour elles, un programme commun a plus de sens que 11 actions séparées. En bleu, les 8 communes bien équipées de la côte (Tanger, M'diq, Martil…), qui peuvent servir de relais. La liste des communes du bloc est à droite.

### 5. Centres de proximité : « Où ouvrir les centres ? »

![Centres de proximité](docs/images/05_simulateur.png)

C'est le simulateur. À gauche, on choisit l'objectif (couvrir le plus de monde à 15 minutes, ou réduire la distance moyenne), le nombre de centres (de 1 à 30), le trajet maximum en voiture (15 ou 30 minutes) et la priorité (communes fragiles ou tout le monde).

À droite, le grand chiffre donne les habitants atteints : 2 762 600 avec 10 centres, soit 278 600 de plus qu'en suivant la règle « Grandes villes ». Juste en dessous, notre choix est comparé à trois règles simples (grandes villes, chefs-lieux, au hasard). La courbe montre qu'après une dizaine de centres, chaque centre en plus apporte peu. Le bloc « Combien ça coûte ? » estime le coût d'ouverture, pour un bâtiment neuf ou un bâtiment existant, à partir de vrais projets publics au Maroc : avec 10 centres, de 0,98 M MAD (bâtiments existants) à 30 M MAD (bâtiments neufs), et ce que la règle simple coûterait en plus (détail dans [docs/09_cout_des_centres.md](docs/09_cout_des_centres.md)).

Sur la carte, les points verts sont les centres proposés, l'orange les habitants atteints, le gris ceux qui ne le sont pas encore.

### 6. Méthode et données : « Peut-on vous croire ? »

![Méthode et données](docs/images/06_methode.png)

Cette page explique d'où viennent les chiffres, dans des sections qu'on ouvre une par une : les 6 sources, le coût des centres, le calcul du score, sa fiabilité, les limites, les fichiers CSV à télécharger et les 5 notebooks en HTML.

Pour le fonctionnement interne du site (contrat de données, choix techniques, tests, déploiement), voir [docs/07_site_tizi.md](docs/07_site_tizi.md).

---

## Lancer le projet

### Option 1 : voir le site (2 minutes, Docker seulement)

Il faut [Docker Desktop](https://www.docker.com/products/docker-desktop/) et Git. Ni Python ni Node ne sont nécessaires.

```bash
git clone https://github.com/reda253/fracturenum-tta.git
cd fracturenum-tta
docker compose up -d --build web
```

Ouvrir **http://localhost:8080**. Pour arrêter : `docker compose stop web`.

L'image contient le site compilé, ses données (`web/public/data/`) et les 5 notebooks en HTML. Le site marche aussi sans Internet (une image de relief prend le relais).

> Sous Windows, si la construction échoue avec `additional privileges requested: ... fs.read` :
> ```bash
> docker build -f web/Dockerfile -t tizi-web:latest .
> docker compose up -d --no-build web
> ```
> Si la carte reste vide après une mise à jour, recharger la page sans le cache (Ctrl + F5).

### Option 2 : refaire les analyses (pipeline Python)

```bash
docker compose build jupyter                      # image fracturenum-tta (Python 3.11, conda figé)
docker compose run --rm pipeline                  # tout : make data features analysis
docker compose run --rm pipeline make web-data    # exporter les données du site
docker compose run --rm pipeline pytest           # tests Python
docker compose up -d --build web                  # reconstruire le site avec les nouvelles données
```

| Étape | Commande | Modules |
|---|---|---|
| Collecte | `make data` | `collect` |
| Indicateurs par commune | `make features` | `referential`, `population`, `census`, `connectivity`, `accessibility`, `supplements`, `harmonize` |
| Analyses | `make analysis` | `index`, `validate_ivnc`, `clustering`, `spatial`, `optimize`, `optimize_figures` |
| Données du site | `make web-data` | `export_web` |
| Notebooks en HTML | `make web-notebooks` | `jupyter nbconvert` |

JupyterLab pour explorer : `docker compose up jupyter`, puis http://localhost:8888.

Sans Docker (conda) :

```bash
conda env create -n fracturenum-tta -f environment.yml && conda activate fracturenum-tta
make data && make features && make analysis && make web-data
```

La chaîne complète tourne en moins de 20 minutes.

### Option 3 : développer le site (Node 20+)

```bash
cd web
npm ci
npm run dev      # http://localhost:5173
npm test         # Vitest
npm run e2e      # Playwright
```

Plus de détails : [docs/01_architecture.md](docs/01_architecture.md) et [docs/07_site_tizi.md](docs/07_site_tizi.md).

---

## Organisation du dépôt

```
src/             modules Python du pipeline (python -m src.<module>)
tests/           tests Python (pytest)
notebooks/       exploration, une étape par notebook (01 à 05)
data/raw/        sources téléchargées (non versionnées)
data/interim/    extraits intermédiaires
data/processed/  tables finales des 146 communes, résultats, figures
data/crosswalks/ correspondances de noms faites à la main
web/             le site Tizi (React, MapLibre) et son Dockerfile
docs/            documentation détaillée (une page par partie) et captures du site
report/          rapport global (PDF) et notes de travail
```

| Documentation détaillée | |
|---|---|
| [01. Architecture et reproductibilité](docs/01_architecture.md) | pipeline, Docker, tests, confidentialité |
| [02. Données](docs/02_donnees.md) | sources, harmonisation, valeurs manquantes, contrôles |
| [03. Indice IVNC](docs/03_indice_ivnc.md) | 21 indicateurs, calcul, Monte Carlo, validation |
| [04. Typologie](docs/04_typologie.md) | 4 types, choix de k, stabilité |
| [05. Analyse spatiale](docs/05_analyse_spatiale.md) | Moran, LISA, bloc du Rif |
| [06. Centres de proximité](docs/06_centres_proximite.md) | MCLP, LSCP, p-median, 10 sites, coûts |
| [07. Site Tizi](docs/07_site_tizi.md) | pages, contrat de données, choix techniques, déploiement |
| [08. Recommandations](docs/08_recommandations.md) | discussion, limites, recommandations, feuille de route |
| [09. Coût des centres](docs/09_cout_des_centres.md) | sources des prix, calcul, coût et économie selon N, limites |

---

## Limites

- On ne mesure pas l'usage d'Internet par commune, puisque la donnée n'existe pas. Le score décrit les conditions d'accès, et on ne peut le vérifier vraiment qu'au niveau des 8 provinces.
- Le rang exact d'une commune est incertain, à environ 36 places près au milieu du classement. Il vaut mieux raisonner en classes, en types et en blocs.
- OpenStreetMap est incomplet dans le Rif rural, et 11 communes n'ont aucun bâtiment candidat.
- Les 10 sites sont un ordre de priorité, pas une décision : seuls 2 restent choisis dans tous les scénarios.
- Le coût des centres est un ordre de grandeur (quatre projets connus par la presse, hors de la région) et ne compte que l'ouverture, pas le fonctionnement annuel.
- Les temps de trajet sont calculés en voiture, et le modèle ne tient compte ni de la capacité des centres ni de l'évolution de la demande.

Toutes les limites, avec leurs chiffres : [docs/08_recommandations.md](docs/08_recommandations.md#84-les-sept-limites-qui-comptent).

---

## Données confidentielles

Les fichiers envoyés par les organisateurs (`data/raw/datathon-data/`) sont privés et ne sont pas dans le dépôt. Sans eux, `make features` garde la table déjà calculée `supplements_communes.csv`.

Les coordonnées des douars (`XY_Douars_*`) sont strictement confidentielles :
- ne jamais les partager, les publier ni les afficher sur une carte ;
- ne jamais partager `data/interim/xy_*`.

Le site n'utilise aucune de ces données, et un test le vérifie (`tests/test_export_web.py`).
