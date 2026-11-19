# Rapport d'analyse — injection.csv

Rapport produit par `fygo data report` (fygo.dataset 0.1). Les chiffres du tableau sont arrondis à 6 chiffres significatifs ; les valeurs exactes sont dans `rapport.json`, recalculables par `python3 -m fygo data verify rapport.json`.

## Provenance

| Champ | Valeur |
|---|---|
| fichier | /home/compte-dev/experiments/fygo-donnees/demo/entrees/injection.csv |
| SHA-256 | de74bbb860fcd2d51dea7e447abed2ba226bb52a2daf6ed23846dec21a515605 |
| octets | 89 |
| format | csv |
| encodage | utf-8 |
| délimiteur | ',' |
| feuille | — |
| enregistrements (total) | 4 |
| enregistrements utilisés | 4 |
| filtres | aucun |
| calculé le | 2026-11-19T20:08:55 |
| empreinte du profil | ce68f307a8c94eb016dfe811e923f9263ee319dd677cce407b54c69ff30585a4 |

## Colonnes

| Colonne | Type | Compte | Manquants | Distincts | Min | Max | Moyenne | Médiane | Écart-type | Q1 | Q3 | Valeurs fréquentes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nom | texte | 4 | 0 | 4 | — | — | — | — | — | — | — | '+33 (1), '-cmd (1), '=HYPERLINK("http://exemple.invalid","clic") (1), '@SUM(1+1) (1) |
| montant | entier | 4 | 0 | 4 | 1 | 4 | 2.5 | 2.5 | 1.29099 | 1.75 | 3.25 |  |

Écart-type : échantillon (n − 1). Quartiles : méthode « inclusive » (comme QUARTILE.INCLUS d'un tableur).

## Anomalies

- Doublons de lignes : 0 ligne(s) en trop dans 0 groupe(s)
- Colonnes constantes : aucune
- Colonnes entièrement vides : aucune
- Valeurs aberrantes (IQR) : aucune

## Graphiques

![Valeurs fréquentes de nom](barres_01.svg)
![Distribution de montant (10 classes)](histogramme_02.svg)
