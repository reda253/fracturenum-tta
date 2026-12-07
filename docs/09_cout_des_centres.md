# 9. Combien coûtent les centres

[← Retour au README](../README.md)

Cette partie a été ajoutée après la première version du rapport PDF, elle n'y est donc pas encore. Elle vient de la PR #26.

Programmes : `src/costs.py` (il lit `data/centre_costs.csv` et écrit `web/public/data/costs.json`), et les fonctions `costFor()` et `matchN()` dans `web/src/data/simulator.ts`.

## 9.1 Pourquoi on a ajouté les coûts

Le calcul d'optimisation dit combien de bâtiments il faut. Mais un décideur veut savoir combien ça coûte en dirhams. On a donc ajouté le coût au simulateur, avec en bonus ce que notre méthode fait économiser par rapport aux règles simples.

## 9.2 D'où viennent les prix

Il n'existe pas de prix officiel pour un centre numérique au Maroc. On a donc cherché des projets publics dont le prix a été publié dans la presse. On a ouvert et vérifié ces quatre articles le 6 décembre 2026 :

| Projet | Où et quand | Prix (dirhams) | Ce que le prix comprend |
|---|---|---|---|
| [Centre d'ouverture pour les enfants et les jeunes (INDH)](https://aujourdhui.ma/societe/fquih-ben-salah-une-serie-de-projets-de-developpement-et-daction-sociale-voit-le-jour) | Oulad Ayad (Fquih Ben Salah), 2025 | plus de 3 000 000 | construction et équipement |
| [Maison des jeunes Oum Er-Rbia](https://industries.ma/khenifra-inauguration-et-lancement-de-plusieurs-projets-de-developpement/) | Khénifra, 2024 | 3 000 000 | pas précisé |
| [Maison des jeunes avec salle informatique](https://www.communesmaroc.com/en/province/tan-tan/articles/view/2024/12/tan-tan-inauguration-d-une-maison-des-jeunes-a-tan-tan-pour-pres-de-2-mdh) | Tan-Tan, 2024 | 1 955 000 | pas précisé |
| [Access Center (INDH à 90 %)](https://dpress.ma/fr/2026/09/01/marrakech-access-center-un-espace-de-proximite-pour-renforcer-les-competences-des-jeunes/) | Loudaya (Marrakech), 2026 | 97 568 | équipement seulement |

On en tire deux cas :

| Cas | Prix d'un centre | Basé sur |
|---|---|---|
| On construit un nouveau bâtiment | entre 1 955 000 et 3 000 000 dirhams | les 3 premiers projets |
| On équipe un bâtiment qui existe déjà | 97 568 dirhams | le projet de Loudaya |

Les bâtiments choisis par notre modèle existent déjà (postes, écoles, maisons des jeunes). Le cas « bâtiment existant » est donc le plus proche de ce qu'on propose. Le cas « nouveau bâtiment » donne le prix maximum, au cas où un bâtiment serait en trop mauvais état. Le site affiche ce cas en premier, pour ne pas donner un budget trop optimiste.

## 9.3 Le calcul

Le calcul est volontairement très simple :

```
coût total        = prix d'un centre × nombre de centres
coût par habitant = coût total / nombre d'habitants à moins de 15 minutes d'un centre
```

Pour l'économie, on se pose la question : combien de centres faudrait-il à une règle simple (grandes villes, chefs-lieux, au hasard) pour atteindre autant d'habitants que nos centres ? La différence de nombre de centres, multipliée par le prix d'un centre, donne l'argent économisé.

Exemple avec 10 centres : notre choix atteint 2 762 600 habitants. La règle « grandes villes » a besoin de 16 centres pour atteindre autant de monde. C'est 6 centres de plus, donc 6 × 1 955 000 = 11,7 millions à 6 × 3 000 000 = 18 millions de dirhams en bâtiments neufs.

Le nombre d'habitants atteints vient du fichier du simulateur (`simulator.json`), déjà calculé par l'optimisation. Aucun chiffre n'est tapé à la main.

## 9.4 Les chiffres

Avec un trajet de 15 minutes maximum et la priorité aux communes fragiles :

| Centres | Habitants atteints | Si on construit | Par habitant | Si on équipe l'existant | Par habitant |
|---|---|---|---|---|---|
| 5 | 2 572 700 | 9,8 à 15 millions | 3,8 à 5,8 DH | 0,49 million | 0,19 DH |
| **10** | **2 762 600** | **19,6 à 30 millions** | **7,1 à 10,9 DH** | **0,98 million** | **0,35 DH** |
| 15 | 2 877 400 | 29,3 à 45 millions | 10,2 à 15,6 DH | 1,46 million | 0,51 DH |
| 20 | 2 954 400 | 39,1 à 60 millions | 13,2 à 20,3 DH | 1,95 million | 0,66 DH |
| 30 | 3 077 800 | 58,7 à 90 millions | 19,1 à 29,2 DH | 2,93 millions | 0,95 DH |

Pour les 10 centres qu'on recommande, équiper des bâtiments existants coûte environ 1 million de dirhams, soit 35 centimes par habitant. Même si on devait tout construire, on reste autour de 11 dirhams par habitant.

## 9.5 L'argent économisé grâce au calcul

| Nos centres | Centres qu'il faudrait avec la meilleure règle simple | Centres en plus | Économie (si on construit) | Économie (si on équipe l'existant) |
|---|---|---|---|---|
| 5 | 13 | 8 | 15,6 à 24 millions | 0,78 million |
| **10** | **16** | **6** | **11,7 à 18 millions** | **0,59 million** |
| 15 | 30 | 15 | 29,3 à 45 millions | 1,46 million |
| 20 ou plus | aucune règle simple n'y arrive, même avec 30 centres | | | |

Avec 10 centres, les règles « grandes villes » et « chefs-lieux » ont toutes les deux besoin de 16 centres pour faire aussi bien (le site affiche « grandes villes »). Dans le cas « nouveau bâtiment », ces 6 centres en trop coûteraient 11,7 à 18 millions de dirhams. C'est 37,5 % du budget en plus.

À partir de 20 centres, les règles simples n'arrivent plus du tout à suivre : même avec 30 centres, elles plafonnent à 2 884 700 habitants, alors que nos 20 centres en atteignent déjà 2 954 400. Le site l'écrit alors clairement : « Aucune règle simple n'atteint autant d'habitants, même avec 30 centres ».

## 9.6 Sur le site

Sur la page « Centres de proximité », la carte « Combien ça coûte ? » change en même temps que les réglages du simulateur (nombre de centres, temps de trajet, priorité). Un bouton permet de passer de « nouveau bâtiment » à « bâtiment existant ». Ce choix est gardé dans l'adresse de la page (`?c=existing`), donc on peut envoyer le lien à quelqu'un et il verra la même chose.

La page « Méthode et données » donne les quatre projets avec leurs liens, dans la partie « Le coût des centres ».

![Le simulateur ; la carte « Combien ça coûte ? » commence en bas à droite](images/05_simulateur.png)

## 9.7 Tests

- `tests/test_costs.py` (3 tests) : les prix minimum et maximum sont bons ; un cas inconnu est refusé ; le fichier produit est correct.
- Vitest : avec 10 centres, la règle simple en demande bien 16 ; les totaux sont justes ; le cas « aucune règle n'y arrive » est bien géré ; les dirhams sont écrits à la française.
- Playwright : la carte des coûts s'affiche et le bouton change bien le cas.

## 9.8 Limites

- Ce sont des ordres de grandeur. On se base sur quatre projets trouvés dans la presse, tous hors de la région, et sur un seul projet pour le cas « bâtiment existant ».
- On compte seulement le prix d'ouverture. Le salaire de l'animateur, la connexion et l'entretien de chaque année ne sont pas comptés. Sur plusieurs années, ces frais pèseront sans doute plus que l'ouverture.
- Construire dans les montagnes du Rif peut coûter plus cher que dans les projets qu'on a pris comme exemple.
- Tous les centres ont le même prix. En vrai, ça dépendra de l'état de chaque bâtiment.
- Les unités mobiles qu'on recommande pour les habitants trop loin ne sont pas chiffrées.

Pour avoir des chiffres plus solides, il faudrait demander de vrais devis pour les 10 bâtiments pendant la visite de terrain (étape 0 du calendrier), et estimer ce que coûte un centre chaque année.
