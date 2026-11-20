# Rapport d'analyse — ventes.xlsx

Produit par `fygo data analyse` (fygo.dataanalyse 0.1). Chaque chiffre est suivi de l'identifiant du calcul qui le produit (`[C03]`) ; le détail (formule, filtres, lignes retenues et exclues, empreintes) est dans `journal.json`, recalculable par `python3 -m fygo data verify journal.json`.

Fichier : `/home/compte-dev/experiments/fygo-v010-data/demo-v010/entrees/ventes.xlsx` — SHA-256 `27a2ddf4dcf2241f3fc14912101d2346f0ffed5f0f337c90f60451351a67d733`

## Chiffres clés

- ca total : **638 976,82** [C03]
- lignes retenues : **600** [C03]
- lignes où ca est calculé : **585** [C03]
- 1re valeur de region : **Nord : 142 923,79 (22,4 %)** [C04]

## Points d'attention

- Valeur aberrante : enregistrement n° 309, ca = 70 775,00 (z = 22,69) ; elle représente 54,7 % de ca de region = Centre (rang 3) ; 57,9 % de ca du mois 2025-10. À vérifier avant toute conclusion. [C02, C04, C05]

## Règles de calcul

- mesure : ca = quantite * prix_unitaire * (1 - remise)
- manquants : cellules vides + marqueurs NA, N/A, null, - ; une variable manquante rend la mesure manquante pour la ligne (exclue des sommes, comptée par cause)
- doublons : lignes exactement identiques retirées, première occurrence gardée
- mois : mois(date) = AAAA-MM de la date ; date manquante → mois « (vide) »
- arrondis : valeurs exactes ici ; le rapport arrondit à 2 décimales

## [C01] Qualité des données (profil de toutes les colonnes)

Formule : `profil : compte, manquants, distincts, statistiques`

Lignes : 612 dans le fichier, 600 retenues, 12 doublon(s) retiré(s), 0 exclue(s) par filtre, ca manquant(e) sur 15 ligne(s) (quantite : 5, remise : 6, prix_unitaire : 4).

| Colonne | Type | Renseignées | Manquantes | Distinctes | Min | Max |
|---|---|---|---|---|---|---|
| commande | texte | 600 | 0 | 600 | — | — |
| date | date | 598 | 2 | 289 | 2025-01-01 | 2025-12-31 |
| produit | texte | 600 | 0 | 6 | — | — |
| region | texte | 597 | 3 | 5 | — | — |
| quantite | entier | 595 | 5 | 21 | 1 | 500 |
| prix_unitaire | decimal | 596 | 4 | 18 | 18.52 | 261.45 |
| remise | decimal | 594 | 6 | 4 | 0 | 0.15 |
| paye | booleen | 600 | 0 | 2 | — | — |
| ca | decimal | 585 | 15 | 428 | 18.52 | 70775 |
| mois | texte | 598 | 2 | 12 | — | — |

Doublons exacts restant après dédoublonnage : 0.

Empreinte du résultat : `4c16b57bf0cd6c5356a4eca1cc1c4029af2ed2d19523a73e9e08edb4ef98206a`

## [C02] Valeurs aberrantes de ca

Formule : `IQR 1,5 et \|z\| &gt; 3 sur ca = quantite * prix_unitaire * (1 - remise)`

Lignes : 612 dans le fichier, 600 retenues, 12 doublon(s) retiré(s), 0 exclue(s) par filtre, ca manquant(e) sur 15 ligne(s) (quantite : 5, remise : 6, prix_unitaire : 4).

- IQR : bornes [-1 387,19 ; 2 982,38], 36 valeur(s) hors bornes — enregistrements 3, 5, 39, 58, 59, 70, 113, 140, 156, 166, 187, 192, 201, 225, 247
- z-score > 3 : 1 valeur(s) — n° 309 (70 775,00, z = 22,69)

Empreinte du résultat : `ad0b5fba30fd10e92e05d329e2d5b37c8a24d94dd186a8e66d68bb38c38b5202`

## [C03] Total de ca

Formule : `somme(ca) sur toutes les lignes retenues ; ca = quantite * prix_unitaire * (1 - remise)`

Lignes : 612 dans le fichier, 600 retenues, 12 doublon(s) retiré(s), 0 exclue(s) par filtre, ca manquant(e) sur 15 ligne(s) (quantite : 5, remise : 6, prix_unitaire : 4).

| somme(ca) | compte(ca) | moyenne(ca) | compte(*) |
|---|---|---|---|
| 638 976,82 | 585 | 1 092,27 | 600 |

Empreinte du résultat : `8907852d1f54fd6fa7ef33bfe304c3b08e2ff102a322901bdb4960c80d089779`

## [C04] ca par region (classement)

Formule : `somme(ca) par region, tri décroissant ; ca = quantite * prix_unitaire * (1 - remise)`

Lignes : 612 dans le fichier, 600 retenues, 12 doublon(s) retiré(s), 0 exclue(s) par filtre, ca manquant(e) sur 15 ligne(s) (quantite : 5, remise : 6, prix_unitaire : 4).

| Rang | Valeur | Somme de ca | Lignes | Part |
|---|---|---|---|---|
| 1 | Nord | 142 923,79 | 129 | 22,4 % |
| 2 | Sud | 132 750,78 | 138 | 20,8 % |
| 3 | Centre | 129 323,86 | 77 | 20,2 % |
| 4 | Ouest | 119 665,41 | 131 | 18,7 % |
| 5 | Est | 110 014,90 | 107 | 17,2 % |
| 6 | (vide) | 4 298,08 | 3 | 0,7 % |

Empreinte du résultat : `901326b7e14a96da7e52d91d81ee1a8dcf4dfdac039890e11d65859f5564138f`

## [C05] ca mensuel

Formule : `somme(ca) par mois(date) ; ca = quantite * prix_unitaire * (1 - remise)`

Lignes : 612 dans le fichier, 600 retenues, 12 doublon(s) retiré(s), 0 exclue(s) par filtre, ca manquant(e) sur 15 ligne(s) (quantite : 5, remise : 6, prix_unitaire : 4).

| Mois | Somme de ca | Lignes |
|---|---|---|
| 2025-01 | 59 665,63 | 51 |
| 2025-02 | 40 366,50 | 50 |
| 2025-03 | 45 025,67 | 45 |
| 2025-04 | 55 472,57 | 43 |
| 2025-05 | 47 247,96 | 49 |
| 2025-06 | 44 778,57 | 52 |
| 2025-07 | 45 039,19 | 45 |
| 2025-08 | 47 106,14 | 52 |
| 2025-09 | 51 665,26 | 55 |
| 2025-10 | 122 157,05 | 52 |
| 2025-11 | 31 954,58 | 41 |
| 2025-12 | 44 744,62 | 48 |
| (vide) | 3 753,09 | 2 |

Empreinte du résultat : `a3c415f5a52e706b107ff71b65e14c09a67297589d6e01b3227773cd6768294c`

## [C06] ca par region et par mois

Formule : `somme(ca) : region × mois(date) ; ca = quantite * prix_unitaire * (1 - remise)`

Lignes : 612 dans le fichier, 600 retenues, 12 doublon(s) retiré(s), 0 exclue(s) par filtre, ca manquant(e) sur 15 ligne(s) (quantite : 5, remise : 6, prix_unitaire : 4).

| region | 2025-01 | 2025-02 | 2025-03 | 2025-04 | 2025-05 | 2025-06 | 2025-07 | 2025-08 | 2025-09 | 2025-10 | 2025-11 | 2025-12 | (vide) | (total) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Centre | 5 032,69 | 3 385,74 | 6 886,45 | 4 381,60 | 4 055,01 | 6 803,49 | 4 869,75 | 6 639,73 | 8 584,59 | 76 918,32 | 473,10 | 1 293,38 | — | 129 323,86 |
| Est | 11 579,05 | 6 866,39 | 8 044,42 | 18 684,58 | 3 477,08 | 4 820,02 | 11 773,54 | 8 092,21 | 2 356,88 | 14 823,18 | 9 846,08 | 9 651,48 | — | 110 014,90 |
| Nord | 15 784,30 | 13 731,17 | 11 954,78 | 13 519,02 | 16 312,10 | 17 495,93 | 7 887,79 | 11 249,89 | 5 858,05 | 9 207,68 | 3 398,88 | 12 975,94 | 3 548,25 | 142 923,79 |
| Ouest | 13 562,89 | 8 561,22 | 7 380,50 | 12 611,89 | 4 092,96 | 10 049,03 | 7 872,96 | 12 562,07 | 10 824,26 | 12 355,35 | 5 964,31 | 13 623,12 | 204,84 | 119 665,41 |
| Sud | 13 706,69 | 7 821,98 | 10 759,52 | 6 275,47 | 19 310,81 | 5 610,10 | 12 635,15 | 8 420,69 | 23 196,65 | 8 852,51 | 8 960,50 | 7 200,70 | — | 132 750,78 |
| (vide) | — | — | — | — | — | — | — | 141,55 | 844,83 | — | 3 311,70 | — | — | 4 298,08 |
| (total) | 59 665,63 | 40 366,50 | 45 025,67 | 55 472,57 | 47 247,96 | 44 778,57 | 45 039,19 | 47 106,14 | 51 665,26 | 122 157,05 | 31 954,58 | 44 744,62 | 3 753,09 | 638 976,82 |

Empreinte du résultat : `65142ae49fd85446a7046143cc9ea0cf1e0e909a17ecf0736e762355b74af5bf`

## Graphiques

![ca par region [C04]](graphique_C04.svg) — calcul [C04]
![ca mensuel [C05]](graphique_C05.svg) — calcul [C05]
