# Rapport d'analyse — ubuntu.csv

Rapport produit par `fygo data report` (fygo.dataset 0.1). Les chiffres du tableau sont arrondis à 6 chiffres significatifs ; les valeurs exactes sont dans `rapport.json`, recalculables par `python3 -m fygo data verify rapport.json`.

## Provenance

| Champ | Valeur |
|---|---|
| fichier | /home/compte-dev/experiments/fygo-donnees/demo/entrees/ubuntu.csv |
| SHA-256 | 4d885d8ebe21b26874eb20b54e484f4a0842f5537233952a151ba5300b560358 |
| octets | 3165 |
| format | csv |
| encodage | utf-8 |
| délimiteur | ',' |
| feuille | — |
| enregistrements (total) | 46 |
| enregistrements utilisés | 46 |
| filtres | aucun |
| calculé le | 2026-11-19T20:08:53 |
| empreinte du profil | c9588bc368e4984904a1c2165f8cb3c62be16f1b8a988f684b2739c78272ff97 |

## Colonnes

| Colonne | Type | Compte | Manquants | Distincts | Min | Max | Moyenne | Médiane | Écart-type | Q1 | Q3 | Valeurs fréquentes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| version | texte | 46 | 0 | 46 | — | — | — | — | — | — | — | 10.04 LTS (1), 10.10 (1), 11.04 (1), 11.10 (1), 12.04 LTS (1) |
| codename | texte | 46 | 0 | 46 | — | — | — | — | — | — | — | Artful Aardvark (1), Bionic Beaver (1), Breezy Badger (1), Cosmic Cuttlefish (1), Dapper Drake (1) |
| series | texte | 46 | 0 | 46 | — | — | — | — | — | — | — | artful (1), bionic (1), breezy (1), cosmic (1), dapper (1) |
| created | date | 46 | 0 | 46 | 2004-03-05 | 2026-10-16 | — | — | — | — | — |  |
| release | date | 46 | 0 | 46 | 2004-10-20 | 2027-04-22 | — | — | — | — | — |  |
| eol | date | 46 | 0 | 45 | 2006-04-30 | 2031-05-29 | — | — | — | — | — |  |
| eol-server | date | 11 | 35 | 11 | 2011-06-01 | 2031-05-29 | — | — | — | — | — |  |
| eol-esm | date | 8 | 38 | 8 | 2019-04-26 | 2036-04-23 | — | — | — | — | — |  |
| eol-legacy | date | 7 | 39 | 7 | 2029-04-26 | 2041-04-30 | — | — | — | — | — |  |

Écart-type : échantillon (n − 1). Quartiles : méthode « inclusive » (comme QUARTILE.INCLUS d'un tableur).

## Anomalies

- Doublons de lignes : 0 ligne(s) en trop dans 0 groupe(s)
- Colonnes constantes : aucune
- Colonnes entièrement vides : aucune
- lignes courtes : 39 (premiers : [1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
- Valeurs aberrantes (IQR) : aucune

## Graphiques

![Valeurs fréquentes de version](barres_01.svg)
![Valeurs fréquentes de codename](barres_02.svg)
![Valeurs fréquentes de series](barres_03.svg)
