# 1. Données et table communale harmonisée

> Section du rapport — version du 1er décembre 2026. Chiffres produits par
> `src.harmonize`, relus dans `notebooks/02_harmonize.ipynb`. Table de sortie :
> `data/processed/communes_features.csv` et `communes_features.gpkg`.

## 1.1 Le problème de départ : la donnée cible n'existe pas

La question du datathon porte sur l'usage du numérique dans les 146 communes de
Tanger-Tétouan-Al Hoceïma. Or **aucune source publique ne donne l'usage d'Internet à
l'échelle communale** : le HCP le publie par province et pour la région, croisé par âge,
niveau d'instruction, sexe et milieu. On ne peut donc pas télécharger la réponse ; il
faut décrire chaque commune par des indicateurs indirects, publics et vérifiables, puis
construire l'indice à partir d'eux (section 2).

Ces indicateurs viennent de sources très différentes par leur forme et leur maille :

| Couche | Module | Sources | Maille d'origine |
|---|---|---|---|
| Référentiel | `referential` | RGPH 2024 (HCP), limites OSM | commune |
| Population et relief | `population` | WorldPop 100 m, Copernicus DEM 30 m, GHS-SMOD | grille raster |
| Recensement | `census` | RGPH 2024, tableaux régionaux d'usage d'Internet | commune, douar |
| Accessibilité | `accessibility` | réseau routier et équipements OSM | graphe routier, points |
| Connectivité | `connectivity` | tests de débit Ookla, 7 trimestres | tuiles de ~600 m |
| Compléments | `supplements` | fichiers transmis par les organisateurs | commune, douar |

Chaque module produit une table d'une ligne par commune. Le rôle de `harmonize` est de
les **réunir en une seule table, sans rien perdre ni rien inventer**.

## 1.2 Une clé unique et un référentiel maître

Les limites communales OSM ne portent **aucun code HCP**. Le référentiel les rattache
aux 146 communes du recensement par appariement approché des noms (normalisation des
accents et des préfixes, puis `rapidfuzz` à l'intérieur de chaque province) :
**140 communes** sont appariées automatiquement, les **6** restantes par une table de
correspondance manuelle vérifiée sur carte (`data/crosswalks/`).

Le fichier qui en résulte, `communes_ref.gpkg`, est la **table maître** : il fixe le code,
le nom, la province, le milieu, la population légale et la géométrie. Toutes les autres
couches lui sont jointes ; aucune ne peut le contredire.

## 1.3 Les règles de fusion

`harmonize` joint chaque couche au référentiel sur `code_commune`, en texte. Trois
règles empêchent qu'une valeur soit écrasée en silence :

1. **Mêmes communes, une seule fois.** Une couche doit contenir exactement les 146 codes
   du référentiel, sans doublon. Un code manquant ou en trop arrête le calcul.
2. **Une colonne n'a qu'une source.** Si deux couches produisent une colonne du même
   nom, c'est une erreur. Seuls le nom, la population et la surface peuvent être répétés
   par une couche, et seulement s'ils sont **identiques** au référentiel (population au
   chiffre près, surface à 0,01 km² près) ; la copie est alors supprimée.
3. **Aucune transformation.** `harmonize` ne normalise pas, ne winsorise pas, n'impute
   pas. La table reste en **unités réelles** (minutes, Mbit/s, %), lisible par le site et
   par un décideur ; c'est l'indice qui applique ses transformations.

Le résultat est une table de **146 lignes et 150 colonnes**, dont **52 drapeaux de
qualité**, pour **4 030 222 habitants** : 129 communes rurales et 17 urbaines.

## 1.4 Les valeurs manquantes : jamais zéro

Un vide n'a pas toujours le même sens, et le remplacer par zéro fausse l'indice. La
table distingue trois cas.

| Cas | Colonnes | Communes vides | Traitement |
|---|---|---|---|
| **Structurel** : indicateur défini seulement en milieu rural | distance à la route goudronnée, population en douars dispersés, taille moyenne des douars, couverture des douars | les 17 urbaines | vide gardé ; l'indice normalise ces colonnes sur les 129 rurales |
| **Informatif** : l'absence de mesure est elle-même une information | débit fixe (`fixed_dl_mbps_wmed`) | 16 sans aucun test fixe | vide gardé ; l'indice le lit comme « pas d'accès fixe mesurable » |
| **Ponctuel** | débit et latence mobiles | 1 sans aucun test mobile | vide gardé ; l'axe se calcule sur les autres indicateurs |

Remplacer les vides urbains par zéro donnerait aux 17 villes la **meilleure** note
d'enclavement possible sur des indicateurs qui ne les concernent pas, alors qu'elles
rassemblent près des deux tiers de la population. C'est la décision 7.3 de l'équipe :
**un vide reste un vide**.

Le contrôle partagé `check_commune_table` refuse toute colonne vide à plus de 10 %. Les
colonnes rurales le sont à 11,6 % : `harmonize` les accepte **seulement** si leurs vides
coïncident exactement avec les communes urbaines. Les autres exceptions sont listées une
par une avec leur raison (`ALLOWED_SPARSE`) : le débit fixe, la tendance du débit mobile
(calculée seulement quand les deux périodes passent les seuils d'échantillon) et les six
indicateurs de logement urbain, publiés pour les 37 communes qui ont une partie urbaine.

## 1.5 Les drapeaux de qualité

Chaque indicateur sensible porte une colonne `flag_*` transmise sans modification. Le
vocabulaire est fermé : `observed`, `estimated`, `low_sample`, `missing`, ou un
sous-type écrit `<valeur>_<détail>` (par exemple `estimated_place` pour un équipement
dont la position est estimée). Toute autre valeur arrête le calcul.

Ces drapeaux servent deux fois :

- dans l'**indice**, une valeur `low_sample` compte pour moitié. C'est le cas du débit
  mobile dans 72 communes et du débit fixe dans 60, où Ookla compte moins de 30 tests ou
  moins de 10 appareils ;
- sur le **site**, chaque indicateur d'une fiche communale affiche son statut
  (« observé », « estimé », « faible échantillon »), pour que la fiabilité se lise à côté
  du chiffre.

## 1.6 Les contrôles automatiques

La table n'est écrite que si **tous** les contrôles passent :

| Contrôle | Règle |
|---|---|
| Lignes | 146, codes uniques, égaux au référentiel |
| Population | somme = 4 030 222 ; somme par province égale aux totaux RGPH à 1 habitant près |
| Pourcentages | toutes les colonnes `_pct` dans [0, 100] |
| Valeurs physiques | temps, débits, latences et distances jamais négatifs |
| Cohérence | corrélation de Spearman entre usage d'Internet estimé et analphabétisme négative |
| Drapeaux | vocabulaire fermé, aucun drapeau vide |
| Documentation | chaque colonne a une ligne dans `data/dictionary.csv` |

Le contrôle de cohérence donne **ρ = −0,74** : les communes où l'analphabétisme est
élevé sont celles où l'usage d'Internet estimé est faible, comme attendu. Les autres
liens vont dans le bon sens : débit mobile et fixe +0,41, temps d'accès à
l'administration −0,46.

Le dictionnaire n'est pas un document annexe : c'est lui qui porte, pour chaque colonne,
l'**axe** de l'indice (A à D) et le **sens** (`+` = plus vulnérable quand la valeur
monte). L'indice lit son orientation là, et nulle part ailleurs.

## 1.7 Ce que la table contient

| Axe | Indicateurs disponibles | Exemples |
|---|---|---|
| A — Réseau | 6 | débit mobile médian 28,7 Mbit/s (de 0,1 à 128), latence, débit fixe, tests pour 1 000 habitants |
| B — Compétences | 10 | analphabétisme des femmes 44,6 % en moyenne (de 17,5 à 62,6), niveau primaire ou moins, lecture du français |
| C — Conditions de vie | 13 + 1 | chômage, activité féminine, absence d'eau courante, chauffage au bois, part rurale (C/D) |
| D — Enclavement | 23 | temps d'accès aux services, pente, altitude, dispersion de l'habitat, distance à la route goudronnée |

S'y ajoutent les estimations d'usage d'Internet par petite aire (`*_est_pct`), qui ne
servent **qu'à la validation** et ne sont jamais des entrées de l'indice, et les
indicateurs de la base de pauvreté transmise par les organisateurs, également réservés à
la validation. Les coordonnées des douars, confidentielles, ne sont jamais lues : seuls
des agrégats communaux entrent dans la table.

## 1.8 Limites

- **Une seule date.** La table décrit 2024 ; seules la privation de moyens de
  communication et la pauvreté existent aussi pour 2014.
- **Ookla mesure les utilisateurs, pas la couverture.** Une tuile sans test signifie
  « pas de mesure », pas « pas de réseau » ; d'où la règle de ne jamais remplir de zéro.
- **OSM est incomplet dans le Rif rural.** Les temps d'accès aux services de santé et aux
  écoles primaires sous-estiment l'enclavement là où les équipements ne sont pas
  cartographiés.
- **L'usage d'Internet est estimé**, à partir de la structure par âge et instruction de
  chaque commune : c'est une cible de validation, partiellement liée aux axes B et C par
  construction.

## 1.9 Reproductibilité

```bash
make features                  # les cinq couches, puis python -m src.harmonize
pytest tests/test_harmonize.py
```

- Entrées : `communes_ref.gpkg` et les tables `population_communes.csv`,
  `census_communes.csv`, `accessibility_communes.csv`, `connectivity_communes.csv`,
  `supplements_communes.csv`.
- Sorties : `communes_features.csv` (146 × 150) et `communes_features.gpkg` (même table
  avec les polygones, utilisée pour les cartes et le LISA).
- Tests : **12** dans `tests/test_harmonize.py` — règles de fusion sur de petites tables
  (colonne en double, population divergente, codes manquants, vocabulaire des drapeaux,
  colonnes autorisées vides), puis les contrôles sur la table réelle, dont l'absence de
  zéro à la place des vides urbains et l'égalité entre CSV et GeoPackage.
- Notebook : `notebooks/02_harmonize.ipynb` — aperçu, statistiques par axe, valeurs
  manquantes, drapeaux, corrélations par axe (aide au choix des indicateurs) et cartes.
