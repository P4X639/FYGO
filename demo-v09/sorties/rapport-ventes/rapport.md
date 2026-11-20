# Rapport d'analyse — ventes-cp1252.csv

Rapport produit par `fygo data report` (fygo.dataset 0.2). Les chiffres du tableau sont arrondis à 6 chiffres significatifs ; les valeurs exactes sont dans `rapport.json`, recalculables par `python3 -m fygo data verify rapport.json`.

## Provenance

| Champ | Valeur |
|---|---|
| fichier | /home/compte-dev/experiments/fygo-donnees2/demo-v09/entrees/synth/ventes-cp1252.csv |
| SHA-256 | 8cc35893adbcd28a9b81628baec16f97dbdb933b009115794383bdca16e661a0 |
| octets | 10535 |
| format | csv |
| encodage | cp1252 (supposé : UTF-8 invalide) |
| délimiteur | ';' |
| feuille | — |
| enregistrements (total) | 245 |
| enregistrements utilisés | 245 |
| filtres | aucun |
| valeurs manquantes | cellules vides + marqueurs NA, N/A, null, - |
| calculé le | 2026-11-20T00:10:13 |
| empreinte du profil | 1f6c0f3ae3164ae72c6218d198f55b5e80abb5bbbd26e6597161d858872fc3ba |

## Colonnes

| Colonne | Type | Compte | Manquants | dont marqueurs | Distincts | Min | Max | Moyenne | Médiane | Écart-type | Q1 | Q3 | Valeurs fréquentes |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| id | entier | 245 | 0 |  | 240 | 1 | 240 | 118.102 | 118 | 70.6994 | 57 | 179 |  |
| region | texte | 245 | 0 |  | 4 | — | — | — | — | — | — | — | Nord (62), Est (61), Ouest (61), Sud (61) |
| produit | texte | 245 | 0 |  | 3 | — | — | — | — | — | — | — | A (82), B (82), C (81) |
| ville | texte | 245 | 0 |  | 4 | — | — | — | — | — | — | — | Saint-Étienne (62), Besançon (61), Nîmes (61), Orléans (61) |
| date | date | 245 | 0 |  | 30 | 2026-01-01 | 2026-01-30 | — | — | — | — | — |  |
| unites | entier | 209 | 36 | NA × 12, null × 6, - × 6 | 10 | 1 | 10 | 5.1244 | 5 | 2.81374 | 3 | 7 |  |
| prix | decimal | 245 | 0 |  | 8 | 1.25 | 10 | 5.58673 | 5 | 2.86413 | 2.5 | 7.5 |  |
| valeur | entier | 245 | 0 |  | 3 | -9000 | 10000 | 103.265 | 100 | 860.845 | 100 | 100 |  |

Écart-type : échantillon (n − 1). Quartiles : méthode « inclusive » (comme QUARTILE.INCLUS d'un tableur).

## Anomalies

- Doublons de lignes : 5 ligne(s) en trop dans 5 groupe(s) — exemples (n° d'enregistrement) : [[1, 241], [2, 242], [3, 243], [4, 244], [5, 245]]
- Colonnes constantes : aucune
- Colonnes entièrement vides : aucune

Valeurs aberrantes (règle IQR : hors de [Q1 − 1,5 IQR ; Q3 + 1,5 IQR]) :

| Colonne | Borne basse | Borne haute | Nombre | Exemples (enregistrement : valeur) |
|---|---|---|---|---|
| valeur | 100 | 100 | 2 | 51 : 10000, 52 : -9000 |

## Agrégation : somme(unites), mediane(unites) par region

| region | somme(unites) | mediane(unites) |
|---|---|---|
| Est | 303 | 5 |
| Nord | 306 | 5 |
| Ouest | 148 | 4 |
| Sud | 314 | 6 |

Empreinte du résultat : `f73bd81a2763064d2fe8d0fc00b4c55cef3f444d75110bf1754ec14d7a8ee553`
Valeurs vides ignorées : {"somme(unites)": 36, "mediane(unites)": 36}

## Graphiques

![Distribution de id](histogramme_01.svg)
![compte(*) par region](barres_02.svg)
![compte(*) par produit](barres_03.svg)
![compte(*) par ville](barres_04.svg)
![Distribution de unites](histogramme_05.svg)
![Distribution de prix](histogramme_06.svg)
![Distribution de valeur](histogramme_07.svg)
![somme(id) selon date](courbe_08.svg)
![unites en fonction de id](nuage_09.svg)
![somme(unites) par region](groupby.svg)
