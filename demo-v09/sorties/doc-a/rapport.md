# FYGO OS — analyse de données V0.9 (démonstration)

_FYGO OS, chantier S3 (données et documents produits) — produit le 2026-11-20T06:00:00 par fygo.docreport 0.1 ; empreintes des entrées et des sorties dans `manifeste.json`._

## Résumé

Document produit par `fygo report-doc` à partir de résultats réels de `fygo data` sur un jeu synthétique à réponses connues et sur un jeu public local (distro-info, licence ISC). Chaque chiffre est recalculable : les empreintes des fichiers sources et des résultats figurent dans le document, et celles de toutes les entrées et sorties dans manifeste.json.

Aucune donnée personnelle : jeux synthétiques et publics seulement.

## Profil du jeu synthétique (CP1252, décimales à virgule, marqueurs de manquants)

Profil calculé sur ventes-cp1252.csv ; les marqueurs NA, null et - sont reconnus et comptés.

**Profil des colonnes — profil ; manquants : vides + NA, N/A, null, -**

| colonne | type | compte | manquants | manquants_detail | distincts | min | max | etendue | somme | moyenne | mediane | variance | ecart_type | q1 | q3 | valeurs_frequentes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| id | entier | 245 | 0 |  | 240 | 1 | 240 | 239 | 28935 | 118.102 | 118 | 4998.41 | 70.6994 | 57 | 179 | — |
| region | texte | 245 | 0 |  | 4 | — | — | — | — | — | — | — | — | — | — | Nord (62); Est (61); Ouest (61); Sud (61) |
| produit | texte | 245 | 0 |  | 3 | — | — | — | — | — | — | — | — | — | — | A (82); B (82); C (81) |
| ville | texte | 245 | 0 |  | 4 | — | — | — | — | — | — | — | — | — | — | Saint-Étienne (62); Besançon (61); Nîmes (61); Orléans (61) |
| date | date | 245 | 0 |  | 30 | 2026-01-01 | 2026-01-30 | — | — | — | — | — | — | — | — | — |
| unites | entier | 209 | 36 | « vides » × 12; « NA » × 12; « null » × 6; « - » × 6 | 10 | 1 | 10 | 9 | 1071 | 5.1244 | 5 | 7.91714 | 2.81374 | 3 | 7 | — |
| prix | decimal | 245 | 0 |  | 8 | 1.25 | 10 | 8.75 | 1368.75 | 5.58673 | 5 | 8.20326 | 2.86413 | 2.5 | 7.5 | — |
| valeur | entier | 245 | 0 |  | 3 | -9000 | 10000 | 19000 | 25300 | 103.265 | 100 | 741055 | 860.845 | 100 | 100 | — |

_Données du tableau : `tableau_01.csv`._

Anomalies : 5 ligne(s) en double ; colonnes constantes : aucune ; valeurs aberrantes (IQR) : valeur (2).

> Données : ventes-cp1252.csv — SHA-256 8cc35893adbcd28a9b81628baec16f97dbdb933b009115794383bdca16e661a0 — 245 enregistrement(s) utilisé(s) sur 245 — empreinte du résultat 1f6c0f3ae3164ae72c6218d198f55b5e80abb5bbbd26e6597161d858872fc3ba — fygo.dataset 0.2, calculé le 2026-11-20T00:10:12 ; recalculable par `fygo data verify`.

> Entrée : sorties/profil-ventes-cp1252-csv.json — SHA-256 97239dd90bcfd758812127daada0f6a82e2244058d1780f28531de4fce6c590d — 9182 octets

## Agrégation globale

**Agrégation — groupby ; par (global) ; compte(*), somme(unites), moyenne(unites), mediane(unites), ecart_type(unites), variance(unites), distincts(ville) ; manquants : vides + NA, N/A, null, -**

| compte(*) | somme(unites) | moyenne(unites) | mediane(unites) | ecart_type(unites) | variance(unites) | distincts(ville) |
|---|---|---|---|---|---|---|
| 245 | 1071 | 5.1244 | 5 | 2.81374 | 7.91714 | 4 |

_Données du tableau : `tableau_02.csv`._

> Données : ventes-cp1252.csv — SHA-256 8cc35893adbcd28a9b81628baec16f97dbdb933b009115794383bdca16e661a0 — 245 enregistrement(s) utilisé(s) sur 245 — empreinte du résultat 9c452a840e49e15e26ef9e77568fff665e1f292e4314b6c8a2b2589d7ff8f4f3 — fygo.dataset 0.2, calculé le 2026-11-20T00:10:13 ; recalculable par `fygo data verify`.

> Entrée : sorties/global.json — SHA-256 14edacd641fbfd0594917ed1376e1b5c045c6bfc922b5ab576fbeede4eb459a3 — 4957 octets

## Tableau croisé région × produit

**Tableau croisé — pivot ; compte(*) ; lignes region × colonnes produit ; manquants : vides + NA, N/A, null, -**

| region | A | B | C | (total) |
|---|---|---|---|---|
| Est | 20 | 20 | 21 | 61 |
| Nord | 21 | 21 | 20 | 62 |
| Ouest | 21 | 20 | 20 | 61 |
| Sud | 20 | 21 | 20 | 61 |
| (total) | 82 | 82 | 81 | 245 |

[texte retiré par précaution]

> Données : ventes-cp1252.csv — SHA-256 8cc35893adbcd28a9b81628baec16f97dbdb933b009115794383bdca16e661a0 — 245 enregistrement(s) utilisé(s) sur 245 — empreinte du résultat 7b121df0a7712fc2e08a7d539ad175edbf6dbc70dd0622530fdd40a3a37d02b9 — fygo.dataset 0.2, calculé le 2026-11-20T00:10:13 ; recalculable par `fygo data verify`.

> Entrée : sorties/pivot-compte.json — SHA-256 0229823a5e0321356776ae1094d099d7c97a0037546b573011cf7cca5a1880b0 — 4629 octets

## Unités vendues par date

![compte(*) selon date](graphique_01.svg)

**Série du graphique — graphique ; courbe x=date ; manquants : vides + NA, N/A, null, -**

| date | compte(*) |
|---|---|
| 2026-01-01 | 9 |
| 2026-01-02 | 9 |
| 2026-01-03 | 9 |
| 2026-01-04 | 9 |
| 2026-01-05 | 9 |
| 2026-01-06 | 8 |
| 2026-01-07 | 8 |
| 2026-01-08 | 8 |
| 2026-01-09 | 8 |
| 2026-01-10 | 8 |
| 2026-01-11 | 8 |
| 2026-01-12 | 8 |
| 2026-01-13 | 8 |
| 2026-01-14 | 8 |
| 2026-01-15 | 8 |
| 2026-01-16 | 8 |
| 2026-01-17 | 8 |
| 2026-01-18 | 8 |
| 2026-01-19 | 8 |
| 2026-01-20 | 8 |
| 2026-01-21 | 8 |
| 2026-01-22 | 8 |
| 2026-01-23 | 8 |
| 2026-01-24 | 8 |
| 2026-01-25 | 8 |
| 2026-01-26 | 8 |
| 2026-01-27 | 8 |
| 2026-01-28 | 8 |
| 2026-01-29 | 8 |
| 2026-01-30 | 8 |

_Données du tableau : `tableau_04.csv`._

> Données : ventes-cp1252.csv — SHA-256 8cc35893adbcd28a9b81628baec16f97dbdb933b009115794383bdca16e661a0 — 245 enregistrement(s) utilisé(s) sur 245 — empreinte du résultat 3008154cd9a8b25eef58481053e78411f6fa4c5cdcce60511aed5c79e34b0ee5 — fygo.dataset 0.2, calculé le 2026-11-20T00:10:13 ; recalculable par `fygo data verify`.

> Entrée : sorties/courbe-compte-par-date.json — SHA-256 2056e9a2b2a2372f9041122a570b73dd9ad1743fca7058ff7e134257b7533338 — 5644 octets

## Versions d'Ubuntu (jeu public local)

![compte(*) selon release](graphique_02.svg)

**Série du graphique — graphique ; courbe x=release ; manquants : vides + NA, N/A, null, -**

| release | compte(*) |
|---|---|
| 2004-10-20 | 1 |
| 2005-04-08 | 1 |
| 2005-10-12 | 1 |
| 2006-06-01 | 1 |
| 2006-10-26 | 1 |
| 2007-04-19 | 1 |
| 2007-10-18 | 1 |
| 2008-04-24 | 1 |
| 2008-10-30 | 1 |
| 2009-04-23 | 1 |
| 2009-10-29 | 1 |
| 2010-04-29 | 1 |
| 2010-10-10 | 1 |
| 2011-04-28 | 1 |
| 2011-10-13 | 1 |
| 2012-04-26 | 1 |
| 2012-10-18 | 1 |
| 2013-04-25 | 1 |
| 2013-10-17 | 1 |
| 2014-04-17 | 1 |
| 2014-10-23 | 1 |
| 2015-04-23 | 1 |
| 2015-10-22 | 1 |
| 2016-04-21 | 1 |
| 2016-10-13 | 1 |
| 2017-04-13 | 1 |
| 2017-10-19 | 1 |
| 2018-04-26 | 1 |
| 2018-10-18 | 1 |
| 2019-04-18 | 1 |
| 2019-10-17 | 1 |
| 2020-04-23 | 1 |
| 2020-10-22 | 1 |
| 2021-04-22 | 1 |
| 2021-10-14 | 1 |
| 2022-04-21 | 1 |
| 2022-10-20 | 1 |
| 2023-04-20 | 1 |
| 2023-10-12 | 1 |
| 2024-04-25 | 1 |
| 2024-10-10 | 1 |
| 2025-04-17 | 1 |
| 2025-10-09 | 1 |
| 2026-04-23 | 1 |
| 2026-10-15 | 1 |
| 2027-04-22 | 1 |

_Données du tableau : `tableau_05.csv`._

> Données : ubuntu.csv — SHA-256 4d885d8ebe21b26874eb20b54e484f4a0842f5537233952a151ba5300b560358 — 46 enregistrement(s) utilisé(s) sur 46 — empreinte du résultat 0bd204f94872580828d363c75d5eea62a72a7a243ad7795efcf548a2aec0950a — fygo.dataset 0.2, calculé le 2026-11-20T00:10:13 ; recalculable par `fygo data verify`.

> Entrée : sorties/ubuntu-sorties.json — SHA-256 366e3c55b15dcaf4574bbd9b985d4018cc6b86ef096b0b426d28516073cd560d — 4628 octets

## Mesures de la démonstration

**mesures.csv**

| mesure | valeur | unite |
|---|---|---|
| comparaison_reponses_connues_et_sqlite_code_sortie | 0 | 0 = tout concorde |
| lignes_OK_dans_comparaison | 48 | lignes |
| lignes_ECART_dans_comparaison | 0 | lignes |
| verify_conformes | 16 | résultats |
| data_report_ventes_duree | 0.06 | s |
| data_report_ventes_rss_max | 31092 | Ko |

[texte retiré par précaution]

> Entrée : mesures.csv — SHA-256 eee8d40efa323050b6128eb5fdbc652c2e831fc849e7c9df373e8422ab3f1138 — 266 octets
