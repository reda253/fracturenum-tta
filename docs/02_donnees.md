# 2. Données et table communale harmonisée

[← Retour au README](../README.md)

Le détail de chaque source (adresse, accès, contenu) est dans [`data/sources.md`](../data/sources.md). Le sens de chaque colonne est dans [`data/dictionary.csv`](../data/dictionary.csv).

## 2.1 Six familles de sources, une seule clé

| Couche | Module | Source | Maille |
|---|---|---|---|
| Référentiel | `referential` | RGPH 2024 (HCP), limites OSM | commune |
| Population, relief | `population` | WorldPop 100 m, Copernicus DEM 30 m, GHS-SMOD | raster |
| Recensement | `census` | RGPH 2024, tableaux régionaux d'usage d'Internet | commune, douar |
| Accessibilité | `accessibility` | réseau routier et équipements OpenStreetMap | graphe, points |
| Connectivité | `connectivity` | tests de débit Ookla, 7 trimestres | tuiles ≈ 600 m |
| Compléments | `supplements` | fichiers du datathon, base de pauvreté | commune, douar |

Trois précisions :
- **Ookla** mesure des tests volontaires, pas la couverture. Une tuile sans test veut dire « pas de mesure », jamais « pas de réseau ».
- **WorldPop** (grille de 100 m) est recalibré sur les totaux communaux du RGPH.
- **OpenStreetMap** est la seule source d'équipements publics, mais il est moins complet dans le Rif rural.

## 2.2 Le référentiel et l'appariement des communes

Les limites communales d'OSM n'ont pas de code HCP. Elles sont reliées aux 146 communes du recensement par les noms :
- normalisation des accents, préfixes et articles, puis `rapidfuzz` à l'intérieur de chaque province ;
- **140 communes** sont appariées automatiquement ;
- **6 communes** passent par une table manuelle vérifiée sur carte (`data/crosswalks/`) : Sebt Azzinate, Ain Lahsan, Souk L'qolla, Sahel, Rissana Chamalia, Rissana Janoubia.

Le fichier `communes_ref.gpkg` devient la table maître : code, nom, province, milieu, population légale, géométrie. Aucune autre couche ne peut le contredire.

Limites utilisées : extrait Geofabrik (`admin_level=8`), dans `data/interim/osm_communes_tta.gpkg`. GADM n'est pas utilisé : il précède le découpage actuel et n'a pas Ouezzane ni M'diq-Fnideq.

## 2.3 Les trois règles de fusion

`harmonize` joint chaque couche sur `code_commune`, lu comme du texte (un code peut commencer par zéro).

1. **Mêmes communes, une seule fois.** Chaque couche doit avoir exactement les 146 codes, sans doublon.
2. **Une colonne, une source.** Deux couches avec le même nom de colonne = erreur. Seuls le nom, la population et la surface peuvent être répétés, et seulement s'ils sont identiques au référentiel.
3. **Aucune transformation.** `harmonize` ne normalise pas, ne winsorise pas, n'impute pas. La table reste en unités réelles (minutes, Mbit/s, %). Seul l'indice transforme.

Résultat : **146 lignes × 150 colonnes**, dont **52 drapeaux de qualité**, pour **4 030 222 habitants** (129 communes rurales, 17 urbaines).

## 2.4 Les valeurs manquantes : trois cas, jamais zéro

| Cas | Colonnes | Communes vides | Traitement |
|---|---|---|---|
| Structurel | distance à la route goudronnée, population en douars dispersés… | les 17 urbaines | vide gardé ; l'indice normalise sur les 129 rurales |
| Informatif | débit fixe | 16 sans aucun test fixe | vide gardé ; lu comme « pas d'accès fixe mesurable » |
| Ponctuel | débit et latence mobiles | 1 sans test mobile | vide gardé ; l'axe se calcule sur les autres indicateurs |

Exemple : remplir les vides urbains par zéro donnerait aux 17 villes la meilleure note d'enclavement possible sur des indicateurs qui ne les concernent pas.

## 2.5 Les drapeaux de qualité

Chaque indicateur sensible a une colonne `flag_*` avec un vocabulaire fermé : `observed`, `estimated`, `low_sample`, `missing` (ou un sous-type comme `estimated_place`).

- Dans l'indice, une valeur `low_sample` compte pour moitié (débit mobile dans 72 communes, débit fixe dans 60 : moins de 30 tests ou moins de 10 appareils).
- Sur le site, chaque indicateur affiche son statut : observé, estimé ou faible échantillon.

## 2.6 Les contrôles automatiques

La table n'est écrite que si tous les contrôles passent :

| Contrôle | Règle |
|---|---|
| Lignes | 146 codes uniques, égaux au référentiel |
| Population | somme = 4 030 222 ; par province, égale aux totaux RGPH |
| Pourcentages | toutes les colonnes `_pct` dans [0 ; 100] |
| Valeurs physiques | temps, débits, latences, distances jamais négatifs |
| Cohérence | corrélation négative entre usage d'Internet estimé et analphabétisme (ρ = −0,74) |
| Drapeaux | vocabulaire fermé, aucun drapeau vide |
| Documentation | chaque colonne a une ligne dans `data/dictionary.csv` |

Le dictionnaire porte aussi, pour chaque colonne, l'axe de l'indice (A à D) et le sens (+ si une valeur haute = plus vulnérable). L'indice lit son orientation là, et nulle part ailleurs.

## 2.7 Estimer l'usage d'Internet (cible de validation)

Aucune source ne donne l'usage d'Internet par commune. Il est estimé par **petite aire** : on applique à chaque commune les taux HCP par âge, instruction, sexe et milieu, puis on calibre sur les totaux provinciaux.

Qualité (validation croisée en laissant une province dehors) :

| Indicateur estimé | Erreur absolue moyenne | Écart maximal |
|---|---|---|
| Usage d'Internet | 6,56 points | 15,3 (Ouezzane) |
| Détention de mobile | 3,05 points | 5,8 (Chefchaouen) |
| Détention d'ordinateur | 1,52 point | 2,4 (Tanger-Assilah) |

Ces estimations servent **seulement à vérifier** l'indice. Elles n'entrent jamais dans son calcul.

## 2.8 Limites des données

- **Une seule date** : la table décrit 2024 ; seules la privation de communication et la pauvreté existent aussi en 2014.
- **Ookla mesure les utilisateurs, pas la couverture.**
- **OSM incomplet dans le Rif rural** : la corrélation entre distances HCP et OSM n'est que de 0,07 pour l'école primaire.
- **L'usage d'Internet est estimé**, en partie à partir des mêmes structures (âge, instruction) que les axes B et C.
