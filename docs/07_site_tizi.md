# 7. Le site Tizi

[← Retour au README](../README.md)

*Tizi* veut dire « col » en amazigh : le passage entre deux montagnes.

- En ligne : **https://digitalscore.lsi2.workers.dev**
- En local : `docker compose up -d --build web` puis http://localhost:8080

## 7.1 Pourquoi un site, et pas un tableau de bord

Le public visé (un élu, un chef de service) ne lit pas un CSV. Il doit trouver sa commune, comprendre pourquoi elle est fragile et voir où agir, sans formation.

Un tableau de bord Streamlit était prévu au départ. Il a été abandonné : Streamlit recharge toute la page à chaque clic, ce qui empêche les transitions, le curseur fluide et le relief 3D.

## 7.2 Cinq principes

1. **Une question par page**, une carte principale par page.
2. **Un français simple** : pas de ρ, FDR, LISA ou MCLP à l'écran. Le score devient « score de fragilité sur 100 », une grappe HH devient « un bloc de communes fragiles ». Le détail est dans « Comment c'est calculé ? » et sur la page Méthode.
3. **La carte d'abord** : sur le relief, l'orange foncé se pose sur le Rif.
4. **Des chiffres honnêtes** : populations arrondies à la centaine, incertitude dite en mots, aucun chiffre écrit à la main.
5. **Calme par défaut** : le mouvement explique un changement, il ne décore pas.

## 7.3 Les six pages

| Page | Adresse | Question |
|---|---|---|
| Accueil | `/` | Où en est la région ? |
| Ma commune | `/commune` | Où en est ma commune ? |
| Types de communes | `/profils` | Fragile comment ? |
| Zones prioritaires | `/zones` | Où la fragilité se concentre-t-elle ? |
| Centres de proximité | `/simulateur` | Où ouvrir les centres ? |
| Méthode et données | `/methode` | Peut-on vous croire ? |

Les explications de chaque page, avec captures, sont dans le [README](../README.md#le-site-tizi-page-par-page).

## 7.4 Le site ne calcule rien

```
Pipeline Python  ──►  src/export_web.py  ──►  npm run build  ──►  site statique (nginx / Cloudflare)
data/processed/       web/public/data/*.json
```

- Pas de serveur applicatif, pas de base de données, pas d'API : le site ne peut pas tomber en démo.
- **Le simulateur lit, il ne calcule pas** : les 1 920 solutions (scénarios × N de 1 à 30 × stratégies) sont précalculées. Bouger le curseur lit la bonne ligne. `reach.json` donne, pour chaque site et chaque seuil, les grappes atteintes ; le navigateur en fait l'union.
- Les notebooks ne sont pas relancés : la page Méthode montre leur export HTML.

## 7.5 Le contrat de données

`src/export_web.py` lit seulement `data/processed/` et écrit dans `web/public/data/` :

| Fichier | Contenu | Taille |
|---|---|---|
| `communes.geojson` | contours des 146 communes et des provinces, simplifiés une fois à 100 m | 58 Ko |
| `communes.json` | une fiche par commune : score, rang, axes, type, zone, indicateurs, historique | 13 Ko |
| `types.json` | les 4 types et leur politique | 1 Ko |
| `simulator.json` | les 1 920 solutions d'optimisation | 15 Ko |
| `sites.geojson` | les bâtiments présents dans au moins une solution | 9 Ko |
| `reach.json` | grappes atteintes par site et par seuil | 88 Ko |
| `demand.geojson` | les 3 434 grappes d'habitat, population arrondie | 41 Ko |
| `lscp.json`, `kpis.json`, `validation.json` | recouvrement, chiffres clés, validation | 4 Ko |

Environ 228 Ko compressés, pour un budget de 3 Mo vérifié à chaque export.

Règles :
- **Traçabilité** : chaque fichier porte sa date de génération et le commit Git.
- **Arrondis** : populations à la centaine, pourcentages à une décimale.
- **Géométrie** : simplification une seule fois, à 100 m, pour que deux communes voisines restent collées.

## 7.6 Choix techniques

| Rôle | Choix | Raison |
|---|---|---|
| Construction | Vite, React 19, TypeScript | site statique rapide, typé |
| Carte | MapLibre GL | libre, sans clé d'API, relief 3D |
| Relief | tuiles d'élévation ouvertes + image de relief | le vrai relief du Rif ; l'image prend le relais sans Internet |
| Mouvement | Motion | transitions de page, chiffres qui défilent |
| Style | Tailwind CSS 4 | couleurs et tailles dans un seul fichier |
| Graphiques | ECharts | radar, barres, courbe, nuage |
| Polices | IBM Plex | intégrées, identiques hors ligne |
| Textes | `web/src/copy.fr.ts` | tout le texte au même endroit |

## 7.7 Développer le site (Node 20+)

```bash
cd web
npm ci
npm run dev          # http://localhost:5173
npm test             # tests unitaires (Vitest)
npm run e2e          # tests navigateur (Playwright, utilise Chrome)
E2E_URL=http://localhost:8080 npm run e2e   # mêmes tests sur l'image Docker
npm run build && npm run preview            # version finale, http://localhost:4173
```

Après une analyse modifiée : `make web-data`, puis reconstruire le site (`docker compose up -d --build web`).
Pour les notebooks HTML : `make web-notebooks`. Pour l'image de relief hors ligne : `python -m src.export_web --hillshade` (nécessite les tuiles DEM de `make data`).

**Pièges connus :**
- **Windows** : lancer `npm test` depuis un chemin qui commence par `C:\` (C majuscule). Avec `c:\`, Vitest se charge deux fois et tous les tests échouent.
- **Windows** : si `docker compose build` échoue avec `additional privileges requested: ... fs.read`, construire l'image à la main :
  ```bash
  docker build -f web/Dockerfile -t tizi-web:latest .
  docker compose up -d --no-build web
  ```
- **Carte vide** après une mise à jour : recharger sans le cache (Ctrl + F5).

## 7.8 Confidentialité et tests

L'export ne lit jamais les fichiers bruts du datathon ni les douars. `tests/test_export_web.py` échoue si le code cite ces chemins ou si un fichier publié contient un identifiant de douar ou les champs `X_WGS84` / `Y_WGS84`.

| Niveau | Outil | Ce qui est vérifié |
|---|---|---|
| Export | pytest, 11 tests | fichiers écrits et datés ; 146 communes ; arrondis ; voisins collés ; budget ; confidentialité ; chiffre de référence du simulateur |
| Logique | Vitest, 10 tests | couverture croissante avec N et T ; sites présents dans `reach.json` ; fichiers mal formés rejetés ; recherche sans accents |
| Parcours | Playwright, 5 tests | les six pages s'affichent ; le curseur change le chiffre ; « Tamorot » ouvre sa fiche ; la liste des 146 communes s'affiche |

## 7.9 Déploiement

- **Local** : `docker compose up -d --build web` construit le site, convertit les notebooks en HTML et sert tout avec nginx sur le port 8080.
- **En ligne** : Cloudflare Workers. Chaque fusion dans `main` reconstruit et republie le site ; une construction qui échoue ne remplace pas la version en ligne.
- **Hors ligne** : le relief bascule sur l'image intégrée ; le reste ne dépend d'aucun service.

## 7.10 Limites

- **Un instantané** : après une analyse modifiée, relancer `make web-data`.
- **Un site ne remplace pas une enquête** : il rend l'indice lisible, il ne le valide pas.
- **Accessibilité partielle** : contraste et clavier vérifiés, pas d'audit RGAA formel.
