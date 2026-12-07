# 8. Discussion, limites et recommandations

[← Retour au README](../README.md)

Cette page s'adresse aux décideurs. Elle reprend les sections 9 et 10 du [rapport](../report/rapport_fracturenum_tta_v1.pdf).

## 8.1 La réponse au mandat, en trois phrases

- **Mesurer.** La fracture numérique se concentre sur **29 communes rurales (274 213 habitants)**, et sur **11 communes du Rif** que deux méthodes spatiales indépendantes identifient de la même façon.
- **Caractériser.** Ces communes ne souffrent pas de la même chose : **53 manquent surtout de compétences, 34 sont d'abord enclavées.** Un mât 4G ne remplace pas un médiateur numérique, et l'inverse non plus.
- **Localiser.** **10 bâtiments publics existants** atteignent **72,0 %** de la population à moins de 15 minutes, soit **278 600 habitants de plus** que la meilleure règle intuitive.

## 8.2 Ce que nos résultats établissent

1. **La fracture est spatiale, pas seulement sociale** (Moran 0,509, p = 0,0001) : elle se lit en blocs.
2. **C'est un problème de dispersion, pas de masse** : 6,8 % de la population dans le dernier quintile. Un programme ciblé est finançable ; un programme universel ne l'est pas.
3. **L'optimisation apporte une valeur mesurable**, surtout à petit budget (+7,3 points à 10 centres, +3,7 à 20).
4. **L'équité coûte peu** : viser les personnes vulnérables coûte 0,6 % de couverture.

## 8.3 Ce que nos résultats n'établissent pas

- **Nous ne mesurons pas l'usage du numérique** : aucune source publique ne le permet par commune. L'IVNC mesure les conditions d'accès.
- **Aucune causalité** : un score haut ne veut pas dire qu'un centre y aurait plus d'effet.
- **Les bâtiments ne sont pas validés sur le terrain** : 2 résistent à tous les scénarios, 8 demandent une visite.
- **Les temps sont en voiture** : en transport en commun, la carte changerait.

## 8.4 Les sept limites qui comptent

| Limite | Nature | Effet |
|---|---|---|
| Cible absente | pas de mesure communale de l'usage d'Internet | l'indice décrit l'accès ; validation provinciale |
| MAUP | dépendance au découpage communal | lecture régionale seulement |
| OSM incomplet | équipements ruraux sous-représentés | enclavement surestimé ; 11 communes sans candidat |
| Ookla = usage | tests volontaires, pas la couverture | un vide n'est jamais « pas de réseau » |
| Poids normatifs | poids égaux des 4 axes | la PCA conforte sans prouver |
| Incertitude de rang | intervalle médian de 36 rangs | le rang exact ne peut fonder ni droit ni financement |
| Modèle statique | ni capacité, ni évolution de la demande | les 10 sites = un ordre de priorité, pas un plan d'investissement |

## 8.5 Six recommandations

1. **Faire du bloc rifain un programme**, pas une liste de communes : 11 communes, 142 381 habitants, entre Al Hoceïma et Chefchaouen. Un programme interprovincial plutôt que du saupoudrage.
2. **Ouvrir 10 centres en première phase**, dans les 8 provinces. Après 10, chaque centre apporte peu.
3. **Engager tout de suite les 2 sites robustes** (postes d'Ouezzane Rouida et de Teroual) et confirmer les 8 autres par une visite de terrain.
4. **Traiter le reste par des unités mobiles** : à 10 centres, 1 073 510 habitants restent à plus de 15 minutes ; couvrir tout le monde demanderait 139 sites.
5. **Former dans les 53 communes de type 3** : leur problème est d'abord les compétences (0,72), pas le réseau.
6. **Publier l'indice avec son incertitude**, et ne pas l'utiliser comme critère d'éligibilité au rang près. Le dernier quintile et la robustesse aux 10 000 simulations sont des critères défendables.

## 8.6 Feuille de route

| Phase | Horizon | Actions | Indicateur de réussite |
|---|---|---|---|
| 0 – Confirmer | 0–3 mois | visite des 10 sites ; enquête pilote sur l'usage dans 5 communes ; atelier de pondération avec les services provinciaux | 10 sites validés ou remplacés ; première mesure d'usage observée |
| 1 – Équiper | 3–12 mois | ouverture des 10 centres ; 2 unités mobiles sur le Rif ; plan de médiation pour le type 3 | 72 % de la population à moins de 15 min ; fréquentation documentée |
| 2 – Étendre | 12–24 mois | passage à 20 centres ; observatoire annuel de l'IVNC ; mise à jour du site à chaque campagne | couverture stable ; indicateur suivi dans le temps |

## 8.7 Avec plus de moyens

Par ordre de rentabilité :
1. **Une enquête légère sur l'usage dans 60 communes** (50 ménages chacune, ± 6 points) pour remplacer l'estimation par une mesure.
2. **La couverture réelle par opérateur** (données ANRT).
3. **Une visite de terrain des 10 sites** (état du bâtiment, électricité).
4. **Un modèle dynamique** avec capacité des centres et transport en commun / marche.
5. **Une pondération participative** avec les acteurs provinciaux.

## 8.8 Trois leçons de méthode

- **Un résultat négatif est un résultat** : la carte LISA ne donne aucun « pôle favorisé » comme site naturel. Publié, cela évite une fausse piste.
- **Une chaîne reproductible se paie une fois** : chaque chiffre contesté a été recalculé en quelques minutes.
- **L'incertitude est une information** : elle justifie de raisonner en classes, types et blocs, jamais en palmarès.
