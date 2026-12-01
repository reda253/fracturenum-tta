# 5. Le site Tizi : rendre les résultats lisibles

> Section du rapport — version du 1er décembre 2026. Code dans `web/` et
> `src/export_web.py` ; conception dans `docs/plan_website.md` et `docs/DESIGN.md`.
> Site en ligne : **https://digitalscore.lsi2.workers.dev**

## 5.1 Pourquoi un site, et pas un tableau de bord

Les sections 1 à 4 produisent des tables et des figures. Le public visé — élus,
services de l'État, jury — ne lit pas un CSV : il doit pouvoir **trouver sa commune,
comprendre pourquoi elle est fragile et voir où agir**, sans formation.

Un tableau de bord Streamlit était prévu. Il a été remplacé par un site statique, parce
que Streamlit recharge toute la page à chaque clic et ne permet ni transitions entre
pages, ni curseur fluide, ni relief en 3D. Le site **Tizi** (« col » en amazigh, le
passage entre deux montagnes) reprend tous les résultats dans un format pensé pour un
non-spécialiste.

## 5.2 Les principes

1. **Une question par page, une image principale par page.**
2. **Un français simple, sans jargon à l'écran.** Ni ρ, ni FDR, ni LISA, ni MCLP dans la
   vue principale : le score devient « le score de fragilité, sur 100 », une grappe HH
   devient « un bloc de communes fragiles ». Les détails techniques sont dans un volet
   « Comment c'est calculé ? » ou sur la page Méthode.
3. **La carte d'abord.** Sur le relief, l'orange foncé se pose sur le Rif : on voit
   l'enclavement avant de lire un chiffre.
4. **Des chiffres honnêtes.** Populations arrondies à la centaine, incertitude dite en
   mots, et **aucun chiffre saisi à la main** : tout vient des fichiers exportés.
5. **Calme par défaut.** Le mouvement explique un changement, il ne décore pas.

## 5.3 Les six pages

| Page | Question | Ce qu'elle montre |
|---|---|---|
| Accueil (`/`) | Où en est la région ? | carte des 146 communes, 4 chiffres clés, les 10 communes les plus fragiles, les 4 types |
| Ma commune (`/commune`) | Où en est ma commune ? | score, rang et sa fourchette, axes, indicateurs avec leur fiabilité, évolution 2014 → 2024 |
| Types de communes (`/profils`) | Fragile comment ? | les 4 types de la section 3 et la politique de chacun |
| Zones prioritaires (`/zones`) | Où la fragilité se concentre-t-elle ? | le bloc de 11 communes du Rif et les communes de la grappe |
| Centres de proximité (`/simulateur`) | Où ouvrir les centres ? | habitants atteints selon le nombre de centres, le temps et la priorité, comparés aux règles simples |
| Méthode et données (`/methode`) | Peut-on vous croire ? | sources, calcul du score, validation, limites, téléchargements, notebooks |

Les chiffres de la page d'accueil reprennent ceux des sections 2 à 4 : **29 communes très
fragiles** (274 200 habitants), **39 points d'écart** entre Chefchaouen et
Tanger-Assilah. Le simulateur, réglé sur 10 centres, 15 minutes et la priorité aux
communes fragiles, affiche **2 762 600 habitants atteints**, soit **278 600 de plus**
qu'avec la règle des plus grandes communes, comme au §4.3.1.

## 5.4 Architecture : le site ne calcule rien

```
pipeline Python            export                       construction        hébergement
data/processed/*.csv   →   python -m src.export_web  →  npm run build   →   site statique
.gpkg, .parquet            web/public/data/*.json       web/dist/
```

- **Pas de serveur, pas de base de données.** Le navigateur charge une fois quelques
  fichiers JSON, puis tout se passe localement. Le site ne peut donc pas tomber pendant
  une démonstration faute de serveur.
- **Le simulateur est une consultation, pas un calcul.** Les 1 920 solutions de la
  section 4 (scénarios × N de 1 à 30 × stratégies) sont précalculées ; déplacer le
  curseur lit la bonne ligne. Pour colorer les grappes atteintes, `reach.json` donne,
  pour chaque site et chaque seuil de temps, les grappes qu'il touche, et le navigateur
  en fait l'union.
- **Les notebooks ne sont pas réexécutés.** La page Méthode renvoie à leur export HTML,
  produit avec leurs sorties.

### 5.4.1 Le contrat de données (`src/export_web.py`)

L'export lit **uniquement** les sorties déjà produites dans `data/processed/` et écrit dix
fichiers :

| Fichier | Contenu | Taille compressée |
|---|---|---|
| `communes.geojson` | contours des 146 communes et des provinces | 58 Ko |
| `communes.json` | une fiche par commune : score, rang, axes, type, zone, indicateurs, historique | 13 Ko |
| `types.json` | les 4 types et leur politique | 1 Ko |
| `simulator.json` | les solutions de l'optimisation | 15 Ko |
| `sites.geojson` | les bâtiments qui apparaissent dans au moins une solution | 9 Ko |
| `reach.json` | grappes atteintes par site et par seuil de temps | 88 Ko |
| `demand.geojson` | les 3 434 grappes d'habitat, population arrondie | 41 Ko |
| `lscp.json`, `kpis.json`, `validation.json` | recouvrement, chiffres clés, points de validation | 4 Ko |

Au total **228 Ko compressés**, pour un budget de 3 Mo vérifié à chaque export. Trois
règles s'appliquent à tous les fichiers :

- **traçabilité** : chaque fichier porte sa date de génération et le commit Git d'où il
  vient, de sorte qu'un export périmé se voit ;
- **arrondis** : populations à la centaine, pourcentages à une décimale ;
- **géométrie** : les frontières communes sont simplifiées **une seule fois** à 100 m,
  pour que deux communes voisines restent collées sur la carte.

### 5.4.2 La confidentialité

L'export **ne lit jamais** les fichiers bruts des organisateurs ni les extraits de
validation sur les douars, et aucun fichier publié ne contient un code ou une coordonnée
de douar. Ce n'est pas une consigne mais un **test** : `tests/test_export_web.py` échoue
si le code de l'export cite l'un de ces chemins, ou si un fichier publié contient un
identifiant de douar ou les champs `X_WGS84` / `Y_WGS84`.

## 5.5 Choix techniques

| Rôle | Choix | Raison |
|---|---|---|
| Construction | Vite, React 19, TypeScript | site statique rapide, typé de bout en bout |
| Carte | MapLibre GL | libre, sans clé, relief 3D, survol et zoom fluides |
| Relief | tuiles d'élévation ouvertes + image de relief intégrée | vrai relief du Rif ; l'image prend le relais sans Internet |
| Mouvement | Motion | transitions de page, chiffres qui défilent |
| Style | Tailwind CSS 4 | les couleurs et tailles du design dans un seul fichier |
| Graphiques | ECharts | radar, barres, courbe et nuage avec une seule bibliothèque |
| Polices | IBM Plex, intégrées au site | identiques hors ligne |
| Textes | `web/src/copy.fr.ts` | tout le texte au même endroit, relu par chaque responsable d'analyse |

La palette orange en cinq classes est **la même que celle des figures du rapport**
(§3.8) : une commune a la même couleur sur le site, dans le rapport et dans les
notebooks.

## 5.6 Déploiement et livraison continue

- **Image Docker** : `docker compose up -d --build web` construit le site, convertit les
  cinq notebooks en HTML et sert le tout avec nginx sur `http://localhost:8080`. Ni
  Python ni Node ne sont nécessaires sur la machine.
- **Mise en ligne** : le site est publié sur **https://digitalscore.lsi2.workers.dev**.
  Le dépôt est relié à Cloudflare Workers : chaque fusion dans `main` reconstruit et
  republie le site ; une construction qui échoue — erreur de type par exemple — ne
  remplace pas la version en ligne.
- **Hors ligne** : sans réseau, le relief bascule sur l'image intégrée ; le reste du site
  ne dépend d'aucun service externe. La démonstration du jury ne dépend donc pas de la
  connexion de la salle.

## 5.7 Tests

| Niveau | Outil | Ce qui est vérifié |
|---|---|---|
| Export | pytest, 11 tests | chaque fichier écrit et daté ; 146 communes alignées sur la géométrie ; chaque site d'une solution exporté ; arrondis ; voisins collés après simplification ; budget de taille ; **confidentialité** ; le chiffre de référence du simulateur égal à celui du §4.3.1 |
| Logique du site | Vitest, 10 tests | consultation du simulateur sur le cas de référence, couverture croissante avec N et T, sites présents dans `reach.json`, coude de la courbe, lecture et rejet des fichiers mal formés, recherche sans accents, incertitude dite en mots, export CSV |
| Parcours | Playwright, 5 tests | chaque page s'affiche sans erreur, le curseur change le chiffre, la recherche « Tamorot » ouvre sa fiche, l'introduction se passe, « Voir la liste » affiche les 146 communes |

## 5.8 Limites

- **Instantané.** Le site montre l'état des sorties au moment de l'export ; après une
  analyse modifiée, il faut relancer `make web-data` et fusionner pour le mettre à jour.

## 5.9 Reproductibilité

```bash
make web-data                     # data/processed → web/public/data
make web-notebooks                # notebooks → web/public/notebooks
docker compose up -d --build web  # le site sur http://localhost:8080
pytest tests/test_export_web.py
cd web && npm test && npm run e2e
```
