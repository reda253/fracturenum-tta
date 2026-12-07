# 5. Analyse spatiale : où la fragilité se concentre

[← Retour au README](../README.md)

Code : `src/spatial.py`, `src/maps.py`. Sorties : `data/processed/hotspots.csv`, `hotspots_global.csv`, figures `fig_lisa_*.png`, `fig_moran_scatter.png`.

## 5.1 La vulnérabilité est-elle concentrée ?

Poids spatiaux : contiguïté **Queen**, standardisés en ligne (2 à 9 voisins, 5,1 en moyenne).

> **Moran global sur l'IVNC : I = 0,509, p = 0,0001 (9 999 permutations), z = 9,86.**
> Une commune ressemble à ses voisines bien plus que le hasard ne le voudrait.

Par variable :

| Variable | I de Moran | Seuil FDR | Signif. | HH | LL | HL / LH |
|---|---|---|---|---|---|---|
| IVNC | 0,509 | 0,0065 | 19 | 11 | 8 | 0 / 0 |
| Axe A – infrastructure | 0,460 | 0,0045 | 13 | 4 | 8 | 1 / 0 |
| Axe B – compétences | 0,418 | 0,0068 | 20 | 11 | 9 | 0 / 0 |
| Axe C – socio-économique | 0,331 | 0,0003 | 0 | 0 | 0 | 0 / 0 |
| Axe D – enclavement | 0,670 | 0,0099 | 29 | 17 | 12 | 0 / 0 |
| Usage d'Internet estimé | 0,640 | 0,0123 | 36 | 17 | 18 | 1 / 0 |
| Écart de genre (analphabétisme) | 0,624 | 0,0134 | 39 | 22 | 16 | 0 / 1 |

Lecture :
- **L'enclavement (D) est le plus concentré** : c'est le fait géographique dominant.
- **Les conditions de vie (C) ne forment aucune grappe** : la pauvreté est partout, elle ne se lit pas au niveau communal → politique sociale, pas territoriale.
- **Les compétences (B)** se concentrent ailleurs (Larache, Al Hoceïma) → traiter réseau et médiation séparément.

## 5.2 LISA avec correction des faux positifs

Moran local (LISA) sur l'IVNC, corrigé par **Benjamini–Hochberg** à 5 % (seuil 0,0065). Sans correction, environ 7 communes sur 146 seraient « significatives » par hasard. Après correction : **19 communes**.

| Classe | Sens | Communes | Action |
|---|---|---|---|
| HH | vulnérable entourée de vulnérables | 11 | programme provincial ou intercommunal |
| LL | favorisée entourée de favorisées | 8 | pôles d'appui, relais |
| HL | poche vulnérable en zone favorisée | 0 | — |
| LH | pôle favorisé en zone vulnérable | 0 | — |

## 5.3 Le bloc des onze communes fragiles du Rif

**11 communes HH, 142 381 habitants (3,5 %), IVNC moyen 69,25.**
- 10 communes contiguës : Abdelghaya Souahel, Bni Ahmed Imoukzan, Bni Bouchibet, Bni Bounsar, Bni Rzine, Issaguen, Ketama, Ouaouzgane, Taghzout, Tamorot ;
- plus Sidi Bouzineb, isolée ;
- 8 à Al Hoceïma, 3 à Chefchaouen ; 10 de type 4, 1 de type 3.

Les 8 communes **LL** forment deux grappes littorales : Tanger, Gueznaia, Laaouama, Al Bahraoyine, Ksar Sghir ; et M'diq, Martil, Mallalienne.

![Page Zones prioritaires](images/04_zones.png)

Deux contrôles :
- **Getis–Ord Gi\*** : les 11 HH sont aussi des points chauds significatifs.
- **KNN-6** (au lieu de Queen) : 18 communes changent de classe, aucune ne passe de HH à LL. Localisation robuste, périmètre exact à lire comme une tendance.

**Résultat négatif assumé** : aucune commune LH ni HL. L'idée d'un « pôle favorisé entouré de communes vulnérables » comme site naturel pour un centre n'est pas soutenue par les données. **Les sites des centres viennent donc de l'optimisation** ([06_centres_proximite.md](06_centres_proximite.md)), pas de la carte LISA.

## 5.4 Croisement avec l'usage d'Internet (LISA bivarié)

IVNC × usage d'Internet estimé : 2 HH, 15 LH, 3 LL, 16 HL.
- Les **16 HL** (Ouezzane 14, Larache 2) : commune vulnérable dans un voisinage peu connecté = **double peine**, cible prioritaire de la médiation.
- Les **15 LH** : le littoral déjà connecté (Tanger, Assilah, Martil, M'diq).

Résultat indicatif : l'usage communal est estimé, pas observé.

## 5.5 Un standard cartographique unique

Toutes les cartes sortent du même module `src/maps.py` :
- palette orange en 5 quintiles : `#FDF1DE → #F6C89A → #E8935C → #C25A2C → #7E2A10` ;
- couleurs LISA : HH `#d7191c`, LL `#2c7bb6`, HL `#fdae61`, LH `#abd9e9`, non significatif `#eeeeee` ;
- contours de provinces, flèche du nord, échelle 20 km, ligne de source, export 200 dpi.

La même palette est utilisée sur le site : une commune a la même couleur partout.

## 5.6 Limites

- **MAUP** : une commune de montagne immense pèse autant qu'un quartier urbain.
- **Plancher de permutation** : avec 999 permutations, aucune commune ne pourrait passer le seuil FDR. Le module tourne à 9 999 et refuse un seuil impossible.
- **Contiguïté Queen** : ignore les barrières physiques (contrôle KNN-6).
- Le niveau communal masque l'intra-communal : c'est pourquoi l'optimisation travaille sur 3 434 grappes d'habitat.
