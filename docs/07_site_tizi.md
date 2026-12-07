# 7. Le site Tizi

[← Retour au README](../README.md)

*Tizi* veut dire « col » en amazigh : le passage entre deux montagnes.

- En ligne : https://digitalscore.lsi2.workers.dev
- Sur votre ordinateur : `docker compose up -d --build web`, puis ouvrir http://localhost:8080

## 7.1 Pourquoi un site

Nos résultats sont des tableaux et des cartes. Mais un élu ou un chef de service ne va pas ouvrir un fichier Excel de 150 colonnes. Il veut trouver sa commune, comprendre pourquoi elle est fragile et savoir où agir. Le site est fait pour ça, et il s'utilise sans formation.

Au départ, on avait prévu un tableau de bord avec Streamlit. On a changé d'avis : Streamlit recharge toute la page à chaque clic, ce qui empêche d'avoir une carte en relief fluide et un curseur qui réagit tout de suite.

## 7.2 Comment on l'a pensé

Chaque page répond à une seule question et a une carte principale.

Le texte est en français simple. On n'affiche pas de mots techniques comme « LISA » ou « MCLP ». Par exemple, on dit « score de fragilité sur 100 » au lieu de « IVNC », et « bloc de communes fragiles » au lieu de « grappe HH ». Ceux qui veulent les détails les trouvent dans « Comment c'est calculé ? » ou sur la page Méthode.

La carte passe en premier : avec le relief, on voit l'orange foncé sur les montagnes du Rif avant même de lire un chiffre.

On a voulu des chiffres honnêtes. Les populations sont arrondies à la centaine (afficher 2 762 636 au lieu de 2 762 600 ne rend pas le chiffre plus vrai). Le doute est dit en mots, par exemple « parmi les 20 plus fragiles dans 6 simulations sur 10 ». Et aucun chiffre n'est tapé à la main dans le code du site.

Les animations sont là pour montrer qu'une chose change, pas pour décorer.

## 7.3 Les six pages

| Page | Adresse | La question |
|---|---|---|
| Accueil | `/` | Où en est la région ? |
| Ma commune | `/commune` | Où en est ma commune ? |
| Types de communes | `/profils` | Fragile de quelle façon ? |
| Zones prioritaires | `/zones` | Où la fragilité se concentre-t-elle ? |
| Centres de proximité | `/simulateur` | Où ouvrir les centres ? |
| Méthode et données | `/methode` | Peut-on vous croire ? |

Chaque page est expliquée, avec une capture d'écran, dans le [README](../README.md#le-site-tizi-page-par-page).

## 7.4 Le site ne calcule rien

Tous les calculs sont faits avant, par les programmes Python. Le site lit seulement les résultats.

```
Calculs Python  ──►  export en petits fichiers  ──►  construction du site  ──►  site en ligne
```

Ça a plusieurs avantages :
- Il n'y a pas de serveur ni de base de données. Rien ne peut tomber en panne pendant une présentation.
- Le simulateur est très rapide, parce qu'il ne calcule rien. Toutes les réponses possibles (1 920) sont préparées à l'avance. Quand on bouge le curseur, le site va juste lire la bonne réponse.
- Les notebooks ne sont pas relancés : la page Méthode affiche une copie de leurs résultats.

## 7.5 Les fichiers que le site lit

Le programme `src/export_web.py` prend les résultats dans `data/processed/` et écrit de petits fichiers dans `web/public/data/` :

| Fichier | Ce qu'il contient | Taille |
|---|---|---|
| `communes.geojson` | les frontières des 146 communes et des provinces | 58 Ko |
| `communes.json` | une fiche par commune : score, rang, notes, type, bloc, indicateurs, évolution | 13 Ko |
| `types.json` | les 4 types et ce qu'il faudrait faire pour chacun | 1 Ko |
| `simulator.json` | les 1 920 réponses du simulateur | 15 Ko |
| `sites.geojson` | les bâtiments qui peuvent être choisis | 9 Ko |
| `reach.json` | pour chaque bâtiment, les habitations qu'il peut atteindre | 88 Ko |
| `demand.geojson` | les 3 434 groupes d'habitations | 41 Ko |
| `lscp.json`, `kpis.json`, `validation.json` | les chiffres clés et les vérifications | 4 Ko |
| `costs.json` | le prix d'ouverture d'un centre et ses sources (ajouté après le rapport, voir [09_cout_des_centres.md](09_cout_des_centres.md)) | 1 Ko |

En tout, environ 228 Ko : le site se charge vite, même avec une connexion lente.

Quelques précautions :
- Chaque fichier garde sa date de création, pour qu'on voie tout de suite s'il est ancien.
- Les populations sont arrondies à la centaine et les pourcentages à un chiffre après la virgule.
- Les frontières sont simplifiées une seule fois pour toute la carte. Si on simplifiait chaque commune séparément, des petits trous apparaîtraient entre deux communes voisines quand on zoome.

## 7.6 Les outils utilisés

| Pour | On a utilisé | Pourquoi |
|---|---|---|
| Construire le site | Vite, React 19, TypeScript | rapide, et les erreurs sont repérées avant la mise en ligne |
| La carte | MapLibre GL | gratuit, sans clé, avec relief en 3D |
| Le relief | données d'altitude ouvertes + une image de secours | si Internet coupe, l'image prend le relais |
| Les animations | Motion | transitions entre pages, chiffres qui défilent |
| Les couleurs et tailles | Tailwind CSS 4 | tout est défini au même endroit |
| Les graphiques | ECharts | radar, barres, courbe |
| La police | IBM Plex | incluse dans le site, donc identique sans Internet |
| Les textes | `web/src/copy.fr.ts` | tous les textes du site dans un seul fichier, facile à relire |

## 7.7 Travailler sur le site

Il faut Node 20 ou plus récent.

```bash
cd web
npm ci
npm run dev          # le site s'ouvre sur http://localhost:5173 et se met à jour à chaque changement
npm test             # tests rapides (Vitest)
npm run e2e          # tests dans un vrai navigateur (Playwright)
E2E_URL=http://localhost:8080 npm run e2e   # les mêmes tests sur la version Docker
npm run build && npm run preview            # la version finale, sur http://localhost:4173
```

Si vous changez un calcul : relancer `make web-data`, puis reconstruire le site (`docker compose up -d --build web`).
Pour mettre à jour les notebooks affichés sur le site : `make web-notebooks`.

Problèmes qu'on a rencontrés :
- Sous Windows, il faut lancer `npm test` depuis un chemin qui commence par `C:\` avec un C majuscule. Avec `c:\` en minuscule, tous les tests échouent.
- Sous Windows, si `docker compose build` affiche `additional privileges requested: ... fs.read`, construire l'image à la main :
  ```bash
  docker build -f web/Dockerfile -t tizi-web:latest .
  docker compose up -d --no-build web
  ```
- Si la carte reste vide après une mise à jour, recharger la page avec Ctrl + F5.

## 7.8 Confidentialité et tests

Le site n'utilise jamais les données confidentielles des douars. Un test (`tests/test_export_web.py`) le vérifie : il échoue si le code de l'export essaie de lire ces fichiers, ou si un fichier du site contient un identifiant ou des coordonnées de douar.

| Ce qu'on teste | Outil | Exemples de vérifications |
|---|---|---|
| Les fichiers exportés | pytest, 11 tests | il y a bien 146 communes ; les chiffres sont arrondis ; la taille reste petite ; rien de confidentiel |
| La logique du site | Vitest, 10 tests | plus de centres = plus d'habitants atteints ; la recherche marche sans accents |
| Le site dans un navigateur | Playwright, 5 tests | les 6 pages s'ouvrent ; le curseur change le chiffre ; taper « Tamorot » ouvre sa fiche |

## 7.9 Mise en ligne

- Sur votre ordinateur, `docker compose up -d --build web` construit le site et le sert sur le port 8080.
- En ligne, le site est hébergé sur Cloudflare. À chaque mise à jour de la branche `main` sur GitHub, il se reconstruit tout seul. Si la construction échoue, l'ancienne version reste en ligne.
- Sans Internet, le site marche aussi : le relief passe sur l'image de secours.

## 7.10 Limites

- Le site montre les résultats au moment où ils ont été exportés. Si on change un calcul, il faut refaire l'export.
- Le site rend le score facile à lire, mais il ne le rend pas plus juste : les limites des autres pages restent valables.
- On a vérifié le contraste des couleurs et la navigation au clavier, mais on n'a pas fait d'audit d'accessibilité officiel.
