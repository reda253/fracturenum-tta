# Sources de données

Vérification d'accès effectuée le 2026-11-18.

## Recensement (HCP)

| Source | URL | Accès | Maille | Contenu vérifié |
|---|---|---|---|---|
| Indicateurs RGPH 2024 (xlsx, 7,6 Mo) | https://www.hcp.ma/file/242671/ | Téléchargement direct | Commune (146 communes TTA + 4 arrondissements) | Population, âge, sexe, analphabétisme 10+/15+, niveau d'études, langues lues, chômage, activité, statut pro, handicap, scolarisation ; logement : électricité, eau, assainissement, type de logement. **Pas d'usage d'Internet ni d'équipement TIC.** Somme des communes TTA = 4 030 222 |
| CEE 2023/2024 par commune (xlsx) | https://www.hcp.ma/file/242672/ | Téléchargement direct | Commune | Nombre d'établissements économiques par commune |
| Population et ménages par douar TTA (xlsx) | https://www.hcp.ma/region-tanger/attachment/2814273/ | Téléchargement direct | Douar (~3 020 lignes) | Code douar, commune, type de douar (groupé/dispersé), ménages, population, sexe, grands groupes d'âge, état matrimonial. Pas de coordonnées |
| Note régionale RGPH 2024 TTA (PDF, 54 p.) | https://m.hcp.ma/file/244113 | Téléchargement direct | Région / province | **Usage d'Internet, téléphone mobile, ordinateur** : par province (p. 23-25) et, au niveau régional, par sexe × milieu, âge, niveau d'études (p. 49-50) → base de l'estimation petits domaines |
| Plateforme RGPH 2024 (Superset) | https://resultats2024.rgphapps.ma | API publique `/api/v1/chart/{id}/data/` sans authentification | Commune | Mêmes thèmes que le xlsx + **distance moyenne des logements à la route goudronnée (km)** par commune. Pas d'indicateur TIC |

## Données transmises par les organisateurs du Datathon (25/11/2026)

Reçues par e-mail, **non téléchargeables** : à placer dans `data/raw/datathon-data/` (ignoré par git et par Docker). Lues par `src/supplements.py` et `src/validate_xy.py`.

| Fichier | Maille | Contenu | Usage |
|---|---|---|---|
| Indicateurs démographiques et socio-économiques RGPH 2024 | Commune | Identique au fichier hcp.ma/file/242671 | Déjà utilisé par `census` |
| CEE 2023/2024, principaux résultats par commune | Commune | Identique au fichier hcp.ma/file/242672 | Déjà utilisé par `census` |
| Population et ménages par douar | Douar (3 017) | 1re feuille identique au fichier hcp.ma ; **2e feuille : distances moyennes à la route goudronnée, à la route carrossable, à l'école primaire, au collège, au lycée et à l'établissement de santé** (2 430 douars renseignés, « X » sinon) | `dist_*_km` (moyennes pondérées par la population des douars, communes rurales) |
| Cartographie de la pauvreté multidimensionnelle (mai 2025, .xls) | Commune, 2014 et 2024 | IPM, taux de pauvreté H, intensité A, vulnérabilité, privations par indicateur dont **« Actifs : moyens de communication »**. Tanger au niveau « préfecture d'arrondissement » | Seule mesure TIC **observée** par commune : validation de `internet_use_est_pct` (ρ de Spearman = −0,49) |
| Indicateurs communaux du parc de logement urbain 2024 | Partie urbaine des communes (37) | Vacance, logement précaire, raccordement aux réseaux électricité / eau / assainissement, taux de déficit quantitatif | `urb_*` (contexte des communes urbaines) |
| Coordonnées (X, Y) des douars de la préfecture de Tanger-Assilah | Douar (149) | WGS84 | **STRICTEMENT CONFIDENTIEL** : usage limité au Datathon, ne jamais partager, publier, committer ni cartographier point par point. Seules des statistiques agrégées sortent (`xy_validation_summary.csv`). Le fichier par douar `data/interim/xy_validation_douars.csv` n'a pas de coordonnées mais garde le code du douar : croisé avec le classeur des douars, il permet de les ré-identifier, donc il ne doit jamais figurer dans une archive de rendu. Extension possible à toute la région si l'application fonctionne |

## Limites administratives

| Source | URL | Accès | Maille | Remarque |
|---|---|---|---|---|
| HDX COD-AB Maroc | https://data.humdata.org/dataset/cod-ab-mar | API CKAN (le site renvoie 202 aux robots) | **Région + province seulement** (admin2, 69 unités) | Pas de communes |
| GADM 4.1 niveau 4 | https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_MAR_4.json.zip | Téléchargement direct | Commune (1 515 au national) | **Découpage ancien (16 régions)** : pas d'Ouezzane ni de M'diq-Fnideq, nombre de communes ≠ 146 → appariement à refaire |
| geoBoundaries | https://www.geoboundaries.org | API | ADM1-ADM2 seulement | Pas de communes |
| **OSM admin_level=8 (retenu)** | https://download.geofabrik.de/africa/morocco-latest.osm.pbf | Extraction GDAL (`ogr2ogr`, couche multipolygons) | Commune | **146 communes TTA, 8 provinces actuelles, 100 % de la surface régionale (16 157 km²)**. Pas de code HCP (`ref`) → appariement par nom : 140/146 automatiques (≥ 85), 6 à corriger dans `crosswalks/` (Sebt Azzinate, Ain Lahsan, Souk L'qolla, Sahel, Rissana Chamalia/Janoubia). Licence ODbL. Extrait : `data/interim/osm_communes_tta.gpkg` |

## Connectivité

| Source | URL | Accès | Remarque |
|---|---|---|---|
| Ookla Open Data | s3://ookla-open-data (HTTPS : https://ookla-open-data.s3.amazonaws.com) | Public, sans compte | Mobile et fixe, 2025 T1-T4 et 2026 T1-T3 disponibles ; fichier mondial ~380 Mo par trimestre. Licence CC BY-NC-SA |
| OpenCellID | https://opencellid.org | **Jeton gratuit requis** (inscription) | Fichier MCC 604. Licence CC BY-SA |
| ANRT enquête TIC | https://www.anrt.ma/observatoires/enquete-annuelle-marche-des-tic | Web | Benchmark national |
| Giga | https://maps.giga.global | Web | Couche optionnelle écoles |

## Routes et services

| Source | URL | Accès | Remarque |
|---|---|---|---|
| OSM Maroc (Geofabrik) | https://download.geofabrik.de/africa/morocco-latest.osm.pbf | Téléchargement direct, 245 Mo | Mis à jour quotidiennement |

## Relief et population

| Source | URL | Accès | Remarque |
|---|---|---|---|
| Copernicus DEM GLO-30 | https://copernicus-dem-30m.s3.amazonaws.com | Public (tuiles COG 1°, ex. `N35_00_W006_00`, ~35 Mo) | Préférer AWS à spacedata.copernicus.eu (inaccessible au test) |
| WorldPop R2025A 100 m contraint | https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2024/MAR/v1/100m/constrained/mar_pop_2024_CN_100m_R2025A_v1.tif | Téléchargement direct, ~20 Mo | Années 2024 et 2025 disponibles |
| GHSL GHS-POP / SMOD | https://human-settlement.emergency.copernicus.eu/download.php | Téléchargement direct par tuile | |
| Meta HRSL | s3://dataforgood-fb-data/hrsl-cogs/ | Public (COG mondial) | Pas de jeu Maroc sur HDX |
| Kontur Population | https://geodata-eu-central-1-kontur-public.s3.amazonaws.com/kontur_datasets/kontur_population_MA_20220630.gpkg.gz | Téléchargement direct | Alternative hexagonale 400 m |
| Google Open Buildings | https://sites.research.google/gr/open-buildings/ | — | **Ne couvre pas TTA** (0 tuile) |

## Coût des centres (simulateur, `src/costs.py`)

Pas de prix officiel d'un centre numérique : coûts publiés de projets publics réels, articles ouverts et vérifiés le 06/12/2026. Valeurs dans `data/centre_costs.csv`.

| Source | URL | Coût | Remarque |
|---|---|---|---|
| Oulad Ayad, Fquih Ben Salah (aujourdhui.ma, 2025) | https://aujourdhui.ma/societe/fquih-ben-salah-une-serie-de-projets-de-developpement-et-daction-sociale-voit-le-jour | plus de 3 MDH | Construction et équipement d'un centre pour enfants et jeunes, 100 % INDH |
| Khénifra (industries.ma, 2024) | https://industries.ma/khenifra-inauguration-et-lancement-de-plusieurs-projets-de-developpement/ | 3 MDH | Maison des jeunes, partenariat Culture et commune ; contenu du coût non précisé |
| Tan-Tan (communesmaroc.com, 2024) | https://www.communesmaroc.com/en/province/tan-tan/articles/view/2024/12/tan-tan-inauguration-d-une-maison-des-jeunes-a-tan-tan-pour-pres-de-2-mdh | 1,955 MDH (estimé) | Maison des jeunes avec salle informatique ; contenu du coût non précisé |
| Loudaya, Marrakech (dpress.ma, 2026) | https://dpress.ma/fr/2026/09/01/marrakech-access-center-un-espace-de-proximite-pour-renforcer-les-competences-des-jeunes/ | 97 568 DH | Équipement seul, INDH 90 % |
